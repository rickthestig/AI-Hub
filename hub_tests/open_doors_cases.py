"""Hub 1.270.0: what is open to the outside, on one page (hubstore/open_doors.py, hubweb/open_ops.py, docs/open-to-the-outside.md): every kind of way in is there with
who opened it, its last use and its end, is closed by its own operation, says nothing secret, and a reader sees no name of a project they may not open."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, json, os, shutil, subprocess, threading, time, unittest
from pathlib import Path
import store
from hubstore import access, admins, demo, open_doors as ow, plugins as pl, sealed
from hubweb import operations
from hub_tests.admins_cases import AdminBase
from hub_tests.plugin_data_cases import COLLECTOR
__all__=['OpenDoorsTests','OpenDoorsMarkTests','OpenDoorsPageTests']
ROOT=Path(__file__).resolve().parents[1]
DAY=86400

def _sql(q,*a):
 with store.connect() as c: return [dict(r) for r in c.execute(q,a).fetchall()] if q.lstrip().upper().startswith('SELECT') else c.execute(q,a) and None
class _Doors(AdminBase):
 def setUp(self):
  super().setUp(); full=unittest.mock.patch.object(ow,'OW_MAX',10**6); full.start(); self.addCleanup(full.stop)   # a full run leaves more keys than one answer holds
  self.before={r['id'] for r in _sql('SELECT id FROM tokens')}; self.addCleanup(self.shut)   # the keys other classes left are not this one's: neither counted nor closed
 def shut(self):
  with store.connect() as c:
   for t in ('share_links','share_visits','progress_pages','progress_steps','progress_notes','online_pages','online_files','outside_doors','outside_calls','calendar_feeds','preview_openings','market_keys','chat_links','tracker_links','admin_api_keys','scim_tokens','peer_shares',
    'pj_jobs','pj_events','plugin_data_keys','webhooks','git_links','peer_links'): c.execute(f'DELETE FROM {t}')
   c.execute("DELETE FROM meta WHERE key IN ('share_links_on','preview_open','online_pages','chat_actions','marketplace')"); c.execute("DELETE FROM notify_targets WHERE kind='desktop'"); c.execute("DELETE FROM notify_person_targets WHERE kind='desktop'"); c.execute("DELETE FROM plugins WHERE id='"+COLLECTOR['id']+"'")
   for r in c.execute('SELECT id FROM tokens').fetchall():
    if not r['id'].startswith('ps_') and r['id'] not in self.before: store.tokens_revoke_in(c,r['id'])
  from hubstore import preview_open; preview_open._HOST[0]=None; from hubstore import online_pages; online_pages._HOST[0]=None; online_pages.on_forget_kept()
 def mine(self,look=None): return [d for d in (look or self.admin('open_doors'))['doors'] if d['kind'] not in ('key','app') or d['id'].split(':',1)[1] not in self.before]
 def door(self,kind,look=None): return [d for d in self.mine(look) if d['kind']==kind]
 def everything(self):
  """One of each kind, made as a person makes it where that needs nobody outside; the secrets it told, to look for."""
  t=self.t; told=[]; keep=lambda *v: told.extend(str(x) for x in v if x)
  self.admin('share_links_hub_set',on=True); keep(self.admin('share_link_create',project_id=self.p,label='Reviewer '+t)['path'].split('/')[-1])
  keep(self.admin('progress_make',project_id=self.p,title='How it goes '+t)['path'].split('/')[-1])
  store.checkpoint(self.p,store.get_project(self.p,history=False)['revision'],'page',files={'index.html':base64.b64encode(b'<title>x</title><p>Hello').decode()}); store.online_hub_set_of(None,'pages.example.net',None); store.online_hub_set_of(True,None,None); l=store.online_look_of(self.p,'index.html',None,None,None,'page-'+t,'',None); store.online_put_of(self.p,'index.html','page-'+t,l['seen'],True,l['revision'],['index.html'],[],30,None)
  a=self.admin('outside_make',project_id=self.p,name='Form '+t,work=dict(title='Look',text='x')); keep(a['path'].split('/')[-1]); b=self.admin('outside_make',project_id=self.p,name='Signed '+t,proof='signed',work=dict(title='Look',text='x')); keep(b['secret'])
  keep(self.admin('calendar_feed_make',tz='UTC')['path'].split('/')[-1][:-4]); now=time.time()
  self.admin('preview_open_set',on=True); self.admin('preview_open_project_set',project_id=self.p,on=True)
  _sql("INSERT INTO preview_openings(id,preview,task,project,device,service,port,created,expires) VALUES(?,?,?,?,?,?,?,?,?)",'po_'+t,'pv','bt_none',self.p,'dev','web',80,now,now+3600)
  self.admin('market_hub_set',publish=True,public=True); keep(self.admin('market_key_new',label='Friend '+t)['made']['key'])
  self.admin('chat_settings_set',slack_secret='a1'*16,slack_on=True); keep('a1'*16); _sql('INSERT INTO chat_links(id,app,workspace,chat_user,chat_name,account,created) VALUES(?,?,?,?,?,?,?)','cl_'+t,'slack','W','U','maya'+t,'owner',now)
  _sql("INSERT INTO tracker_links(id,kind,name,token,hook_secret,settings,created,updated) VALUES(?,?,?,?,?,?,?,?)",'tl_'+t,'linear','Bugs '+t,sealed.seal('lin_api_secret'+t,'tracker-token:tl_'+t),sealed.seal('hook_secret_'+t*3,'tracker-hook:tl_'+t),'{}',now,now); keep('lin_api_secret'+t,'hook_secret_'+t*3)
  keep(self.admin('admin_api_create',label='Script '+t,scopes=['read'],days=30)['token'],self.admin('scim_token_create',label='Okta '+t)['token'])
  code=self.admin('peer_share_create',project_id=self.p,name='Other hub '+t); keep(code['code'])
  keep(self.admin('peer_job_create',project_id=self.p,partner='Lab',files=['a.txt'],instructions='Look',contract=dict(fields=['ok']),hours=4).get('code'))
  self.admin('plugin_install',manifest=COLLECTOR); self.admin('plugins_hub_set',on=True); self.admin('plugin_turn_on',id=COLLECTOR['id'],approve=pl._pl_perms(pl._pl_manifest(COLLECTOR))); keep(self.admin('plugin_data_key_new',id=COLLECTOR['id'])['key'])
  self.admin('connector_window_open'); keep(self.admin('notify_desktop_add',install='app_'+t*2,name='Desk '+t)['token'])
  self.key=self.admin('tokens_create',label='Laptop '+t); keep(self.key['token']); self.app='oc_'+t
  _sql('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',self.app,'Connector: Claude '+t,'apphash'+t,now); _sql('INSERT INTO oauth_grants(token_id,client_id,refresh_hash,refresh_expires,resource,created) VALUES(?,?,?,?,?,?)',self.app,'c','refreshhash'+t,now+DAY,'r',now); keep('apphash'+t,'refreshhash'+t)
  self.addCleanup(_sql,'DELETE FROM oauth_grants WHERE token_id=?',self.app)
  keep(*(r['hash'] for q in ('share_links','progress_pages','outside_doors','calendar_feeds','admin_api_keys','scim_tokens','market_keys','tokens') for r in _sql(f'SELECT hash FROM {q}'))); return [x for x in told if len(x)>7]

class OpenDoorsTests(_Doors):
 def test_every_kind_is_there_says_no_secret_and_is_closed_by_its_own_operation(self):
  before=self.admin('open_doors'); self.assertEqual({d['kind'] for d in self.mine(before)}-{'sso'},set()); told=self.everything(); got=self.admin('open_doors'); mine=self.mine(got); text=json.dumps(got); self.assertEqual(got['unread'],[])
  self.assertEqual({d['kind'] for d in mine},set(ow.OW_KINDS)-{'invite'}); self.assertEqual({d['state'] for d in mine},{'open'},[d for d in mine if d['state']!='open'])
  for x in told: self.assertNotIn(x,text)
  self.assertEqual(got['pages'],dict(share=1,progress=1,online=1)); self.assertTrue(got['can_close_pages']); self.assertEqual(self.admin('open_doors',brief=True),{k:got[k] for k in ('open','keys','look','look_keys','hidden','unread','pages','reopens')}); self.assertEqual(got['keys'],before['keys']+2)
  share=self.door('share',got)[0]; self.assertEqual((share['name'],share['project'],share['by'],share['last'],share['last_known']),('Reviewer '+self.t,self.p,'the hub account',None,True)); self.assertAlmostEqual(share['ends'],time.time()+30*DAY,delta=99)
  self.assertEqual(self.door('app',got)[0]['name'],'Claude '+self.t); self.assertFalse(self.door('feed',got)[0]['last_known'])
  self.assertIn('Bugs '+self.t,[s['name'] for s in got['sends']])
  for d in mine:
   if d['kind']=='sso': self.assertNotIn('close',d); continue
   self.assertTrue(d['close']['says'],d); self.assertTrue(d['go'],d); r=self.admin(d['close']['op'],**d['close']['args']); left={x['id']:x for x in self.admin('open_doors')['doors']}
   if d['kind']=='tracker': self.assertEqual(left[d['id']]['state'],'switch')
   else: self.assertNotIn(d['id'],left,(d,r))
  self.assertEqual({d['kind'] for d in self.mine()}-{'sso','tracker'},set())
 def test_last_use_is_what_each_door_wrote_down(self):
  self.admin('share_links_hub_set',on=True); s=self.admin('share_link_create',project_id=self.p,label='R')['path']; g=self.admin('progress_make',project_id=self.p,title='P')['path']; c=self.admin('calendar_feed_make',tz='UTC')['path']; o=self.admin('outside_make',project_id=self.p,name='O',work=dict(title='T',text='x'))['path']; k=self.admin('admin_api_create',label='S',scopes=['read'],days=30)['token']
  for p in (s,g,c): self.assertEqual(self.http.get('/'+p,headers={'X-Real-IP':self.ip}).status_code,200,p)
  self.assertLess(self.http.post('/'+o,json=dict(a=1),headers={'X-Real-IP':self.ip}).status_code,300); self.assertEqual(self.http.get('/admin-api/v1/whoami',headers={'Authorization':'Bearer '+k,'X-Real-IP':self.ip}).status_code,200)
  for kind in ('share','progress','calendar','outside','api'): self.assertLess(time.time()-(self.door(kind)[0]['last'] or 0),60,kind)
  self.assertNotIn(self.ip,json.dumps(self.admin('open_doors')))
 def test_a_switch_that_is_off_is_said_and_what_it_would_open_again(self):
  self.admin('share_links_hub_set',on=True); self.admin('share_link_create',project_id=self.p,label='R'); self.admin('progress_make',project_id=self.p,title='P'); off=self.admin('share_link_create',project_id=self.p,label='Off')['link']['id']; self.admin('share_link_off',id=off)
  old=self.admin('share_link_create',project_id=self.p,label='Old',expires_days=1)['link']['id']; _sql('UPDATE share_links SET expires=? WHERE id=?',time.time()-5,old); self.assertEqual([d['name'] for d in self.door('share')],['R'])
  self.admin('share_links_hub_set',on=False); got=self.admin('open_doors'); self.assertEqual((got['open']-len(self.door('sso',got)),got['reopens'],got['can_close_pages']),(0,2,False)); self.assertEqual({d['state'] for d in got['doors'] if d['kind'] in ('share','progress')},{'switch'}); self.assertIn('opens this again',self.door('share',got)[0]['why'])
  self.admin('admin_api_create',label='Until one person',scopes=['read'],days=9); self.admin('scim_token_create'); store.hub_mode_set('single',confirm=True); got=self.admin('open_doors'); now_={k:{d['state'] for d in got['doors'] if d['kind']==k} for k in ('scim','sso')}; self.assertEqual(now_['scim'],{'held'}); self.assertIn('held',now_['sso']); store.hub_mode_set('multi')
 def test_who_may_read_it_and_what_a_narrower_admin_sees(self):
  own,_=self.make_admin('own-'+self.t,'owner'); sec,su=self.make_admin('sec-'+self.t,'security'); aud,_=self.make_admin('aud-'+self.t,'auditor'); ppl,_=self.make_admin('ppl-'+self.t,'people'); plain=self.session('pla-'+self.t)
  for who in (ppl,plain): self.assertIn(self.me(who,'open_doors').status_code,(400,403))
  self.admin('share_links_hub_set',on=True)
  hidden=store.create_project('Zebra '+self.t)['id']
  self.admin('share_link_create',project_id=hidden,label='Hidden '+self.t); self.admin('outside_make',project_id=hidden,name='Hidden too '+self.t,work=dict(title='T',text='x')); self.admin('scim_token_create',label='Theirs '+self.t); hub_key=self.admin('tokens_create',label='Hub box '+self.t)['id']
  _sql("INSERT INTO git_links(project,provider,api,repo,branch,token,created) VALUES(?,'github','https://api.github.com','me/zebra','main','sealed',?)",hidden,time.time())
  for who in (sec,aud):
   got=self.me(who,'open_doors').json(); text=json.dumps(got)
   for x in (hidden,'Hidden','Zebra','me/zebra','Theirs '): self.assertNotIn(x,text)
   self.assertGreaterEqual(got['hidden'],3); self.assertEqual(got['pages']['share'],1)
  self.admin('project_member_set',project_id=hidden,user=su,role='viewer'); got=self.me(sec,'open_doors').json(); d=self.door('share',got)[0]; self.assertEqual(d['name'],'Hidden '+self.t); self.assertEqual(self.me(sec,d['close']['op'],**d['close']['args']).status_code,200)
  self.assertFalse([d for d in self.me(aud,'open_doors').json()['doors'] if 'close' in d],'an auditor closes nothing')
  self.assertEqual(self.me(own,'open_doors').json()['hidden'],0); mine=[d for d in self.me(own,'open_doors').json()['doors'] if d['kind']=='scim']; self.assertEqual(mine[0]['name'],'Theirs '+self.t)
  self.assertNotIn('close',next(d for d in got['doors'] if d['id']=='key:'+hub_key),"the hub account's own key is an owner's to take away")
 def test_a_part_that_cannot_be_read_is_named_and_the_rest_is_there(self):
  self.admin('tokens_create',label='Laptop '+self.t)
  def broken(c,x): x.add('service','api','x','half','y'); raise RuntimeError('no such table')
  parts=[(n,broken if n=='admin API keys' else f) for n,f in ow.OW_PARTS]
  with unittest.mock.patch.object(ow,'OW_PARTS',parts): got=self.admin('open_doors')
  self.assertEqual(got['unread'],['admin API keys']); self.assertTrue(self.door('key',got)); self.assertFalse(self.door('api',got))
 def test_wiring(self):
  self.assertIn('open_doors',operations.ADMIN); self.assertNotIn('open_doors',operations.OPS); self.assertNotIn('open_doors',operations.DEVICE); self.assertIn('open_doors',operations.UNAUDITED); self.assertIn('open_doors',admins.ADMIN_ACTOR_OPS); self.assertNotIn('open_doors',demo.VISITOR_OPS)
  self.assertNotIn('open_doors',access.READ_OPS); from hubstore import admin_api; self.assertFalse(any('open_doors' in v for v in admin_api.API_SCOPE_OPS.values())); self.assertEqual(self.http.post('/api/rpc',json=dict(op='open_doors',args=dict(brief=1)),headers=self.web).status_code,400)

class OpenDoorsMarkTests(_Doors):
 def test_marks_and_the_order_they_give(self):
  now=time.time(); self.admin('share_links_hub_set',on=True); make=lambda label,**k: self.admin('share_link_create',project_id=self.p,label=label,**k)['link']['id']
  fine,never,old,gone,ever=make('Fine'),make('Never used',expires_days=90),make('Long ago',expires_days=90),make('By someone gone'),make('No end',expires_days=0)
  _sql('UPDATE share_links SET made=? WHERE id=?',now-31*DAY,never); _sql('UPDATE share_links SET made=?,last_view=? WHERE id=?',now-90*DAY,now-40*DAY,old); _sql('UPDATE share_links SET by=? WHERE id=?','Nobody '+self.t+' (co-owner)',gone)
  rows=self.door('share'); self.assertEqual([(d['name'],d['marks']) for d in rows],[('By someone gone',['gone']),('Never used',['unused']),('Long ago',['unused']),('No end',['noend']),('Fine',[])]); self.assertGreaterEqual(self.admin('open_doors')['look'],4)
  own,u=self.make_admin('own-'+self.t,'owner'); mine=self.me(own,'share_link_create',project_id=self.p,label='Co').json()['link']['id']; self.assertEqual(next(d for d in self.door('share') if d['id']=='share:'+mine)['marks'],[])
  k=self.admin('tokens_create',label='Their laptop '+self.t,user=u)['id']; self.make_admin('two-'+self.t,'owner'); self.admin('person_set',id=u,disabled=True); by={d['id']:d for d in self.admin('open_doors')['doors']}
  self.assertIn('gone',by['share:'+mine]['marks']); self.assertEqual((by['key:'+k]['state'],by['key:'+k]['marks'][:1]),('held',['gone'])); self.assertIn('account is off',by['key:'+k]['why'])
 def test_a_door_that_answers_nobody_now_is_not_called_open(self):
  """Found in the review: the owner's own pause, one person's hub, the stop switch: each is asked at the door, so the page has to say it too."""
  own,u=self.make_admin('own-'+self.t,'owner'); self.make_admin('two-'+self.t,'owner'); path=self.me(own,'calendar_feed_make',tz='UTC').json()['path']; one=lambda kind: [(d['state'],d['why']) for d in self.door(kind)]
  now=time.time(); self.admin('chat_settings_set',slack_secret='a1'*16,slack_on=True); _sql('INSERT INTO chat_links(id,app,workspace,chat_user,chat_name,account,created) VALUES(?,?,?,?,?,?,?)','cl_'+self.t,'slack','W','U','maya'+self.t,'user:'+u,now)
  self.admin('preview_open_set',on=True); self.admin('preview_open_project_set',project_id=self.p,on=True); _sql("INSERT INTO preview_openings(id,preview,task,project,device,service,port,person,created,expires) VALUES(?,?,?,?,?,?,?,?,?,?)",'po_'+self.t,'pv','bt_none',self.p,'dev','web',80,u,now,now+3600)
  for kind in ('calendar','chat_account','preview'): self.assertEqual(one(kind),[('open','')],kind)
  self.admin('guardrail_key_set',id=self.ps(u),settings={'paused':True}); self.assertEqual(self.http.get('/'+path,headers={'X-Real-IP':self.ip}).status_code,404)
  for kind in ('calendar','preview'): [(state,why)]=one(kind); self.assertEqual(state,'held',kind); self.assertIn('paused',why)
  self.admin('guardrail_key_set',id=self.ps(u),settings={'paused':False}); store.hub_mode_set('single',confirm=True)
  try:
   for kind in ('calendar','chat_account'): [(state,why)]=one(kind); self.assertEqual(state,'held',kind); self.assertIn('one person',why)
  finally: store.hub_mode_set('multi')
  self.admin('person_set',id=u,disabled=True); self.assertEqual([x[0] for x in one('chat_account')],['held'])
 def test_every_agent_stopped(self):
  self.admin('tokens_create',label='Laptop '+self.t); self.admin('peer_share_create',project_id=self.p,name='Other '+self.t); self.addCleanup(self.admin,'agents_resume'); self.admin('agents_stop',mode='pause')
  for kind in ('key','hub'): [d]=self.door(kind); self.assertEqual(d['state'],'held',kind); self.assertIn('Every agent is stopped',d['why'])
  self.assertEqual(self.admin('open_doors',brief=True)['keys'],0); self.admin('agents_stop',mode='read_only'); self.assertEqual([d['state'] for d in self.door('key')],['open'])   # they still read
 def test_who_opened_it_with_brackets_in_the_name_and_for_another_hub(self):
  own,u=self.make_admin('own-'+self.t,'owner'); self.admin('person_set',id=u,name='Bob (Berlin)'); self.me(own,'admin_api_create',label='A',scopes=['read'],days=30); self.me(own,'scim_token_create',label='S'); self.assertEqual(self.me(own,'peer_share_create',project_id=self.p,name='Other '+self.t).status_code,200)
  for kind in ('api','scim','hub'): [d]=self.door(kind); self.assertIn('Bob (Berlin)',d['by'],kind); self.assertNotIn('gone',d['marks'],kind)
  self.admin('peer_share_create',project_id=self.p,name='Mine '+self.t); self.assertIn('the hub account',[d['by'] for d in self.door('hub')])
 def test_keys_that_open_nothing_now_are_out_or_held(self):
  a,b,c=(self.admin('tokens_create',label=n+self.t)['id'] for n in ('Ended ','Paused ','Works ')); _sql('UPDATE tokens SET expires=? WHERE id=?',time.time()-9,a); self.admin('guardrail_key_set',id=b,settings={'paused':True}); rows={d['id']:d for d in self.door('key')}
  self.assertNotIn('key:'+a,rows); self.assertEqual((rows['key:'+b]['state'],rows['key:'+c]['state']),('held','open'))
 def test_five_hundred_doors_stay_quick(self):
  now=time.time(); self.admin('share_links_hub_set',on=True)
  with store.connect() as c:
   for i in range(250): c.execute("INSERT INTO share_links(id,hash,project,label,made,by) VALUES(?,?,?,?,?,'the hub account')",(f'sl_{self.t}{i}',f'h{self.t}{i}',self.p,f'L{i}',now)); c.execute('INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)',(f'{self.t}{i}',f'K{i}',f'k{self.t}{i}',now))
  start=time.monotonic(); got=self.admin('open_doors'); took=time.monotonic()-start; self.assertGreaterEqual(len(got['doors']),500); self.assertLess(took,5)
  with unittest.mock.patch.object(ow,'OW_MAX',100): cut=self.admin('open_doors'); self.assertEqual((len(cut['doors']),cut['more']),(100,len(got['doors'])+got['more']-100)); self.assertEqual(cut['open'],got['open'])
 def test_a_name_that_holds_a_secret_is_cleaned(self):
  self.admin('tokens_create',label='box password=hunter2222'); self.assertNotIn('hunter2222',json.dumps(self.admin('open_doors')))

@unittest.skipUnless(shutil.which('node'),'node is not installed')
class OpenDoorsPageTests(_Doors):
 def node(self,**env):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'open_doors_test.js')],capture_output=True,text=True,timeout=240,env=dict(os.environ,**env)); self.assertEqual(r.returncode,0,r.stderr+r.stdout); return r.stdout
 def test_the_page(self): self.assertIn('open-doors.js: ok',self.node())
 def test_every_door_closed_with_its_own_button_over_a_real_server(self):
  import uvicorn, server
  told=self.everything(); uv=uvicorn.Server(uvicorn.Config(server.app,host='127.0.0.1',port=0,log_level='info',access_log=False,lifespan='off')); th=threading.Thread(target=uv.run,daemon=True); th.start(); self.addCleanup(th.join,10); self.addCleanup(setattr,uv,'should_exit',True)
  while not (uv.started and uv.servers and uv.servers[0].sockets): time.sleep(0.02)
  out=json.loads(self.node(AIHUB_OPEN_HUB=f'http://127.0.0.1:{uv.servers[0].sockets[0].getsockname()[1]}',AIHUB_OPEN_MINE=json.dumps([d['id'] for d in self.mine()])).strip().split('\n')[-1])
  for x in told: self.assertNotIn(x,json.dumps(out))
  self.assertGreaterEqual(len(out['all']),20); self.assertEqual(out['left'],[],out); self.assertGreaterEqual(len(out['kept']),len(out['all'])); self.assertRegex(out['end'],'^(1 way in for|Nothing is open)')
