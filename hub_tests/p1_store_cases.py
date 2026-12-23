"""Regression tests for Wave 2 P1 + P2 backend/store/MCP security & bug fixes:
- Security #9: home_claim & home_release blocked on protected projects for non-granted keys
- Security #10: hub-wide viewers blocked from uploading blobs when project_id is empty
- Security #11: security admin blocked by admin_preflight on legal_hold_place(scope='person') and approval_rule_set targeting admins / hub keys
- Security #12: prompt_handoff_reply & MCP handoff_reply blocked under agents_stop(read_only); handoff_report enforces _inbox_allows
- Security #13: hub_status hides alerts & hub-wide counts from restricted/multi-user keys; MAX_FILE enforced on hash-referenced checkpoint & patch_files
- Security #24: audit_trail blocks cloud metadata/link-local & unsafe webhook/TCP-syslog SSRF targets (while keeping local UDP syslog working)
- Bug #8: scratch.py handles line_opcodes() returning None on repetitive files without crashing checkpoint or check_interference
- Bug #9: /me key revocation ops exempt from guardrails/read-only stop; client_latest allowed for read-only keys
- Bug #12: narrower admins can read portal_look
- Bug #17: project_delete & project_data_delete clean up deploy_rules/project_state_settings/sso_members/etc.; search_files/search_context/tasks_list/handoffs_list scope before SQL LIMIT
"""
from hub_tests.fixtures import *  # noqa: F401,F403
import socket
from unittest.mock import patch
from hubstore import audit_trail as _at, guardrails as _gr
from hubweb import login_creds as _lc, portal_login as _pl

__all__=['P1AuthzAndGuardrailsTests','P1StatusLimitsAndSSRFTests','P1ScratchCleanupAndScopingTests']


class _ServerMixin:
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.server=server
  cls.http=TestClient(server.app,raise_server_exceptions=False)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':store.ORIGIN}

 def rpc(self,headers,op,**args):
  return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)

 def ok(self,r):
  self.assertEqual(r.status_code,200,r.text)
  return r.json()


class P1AuthzAndGuardrailsTests(_ServerMixin,unittest.TestCase):
 """Security #9, #10, #11, #12 and Bug #9, #12."""

 def setUp(self):
  self.t=tag()
  self._old_mode=store.teamwork_settings()['mode']
  self.addCleanup(self._cleanup)

 def _cleanup(self):
  try: store.agents_resume()
  except Exception: pass
  try: _lc._put('portal_login',{'on':False})
  except Exception: pass
  try: store.hub_mode_set(self._old_mode,confirm=True)
  except Exception: pass

 def test_home_claim_and_release_blocked_on_protected_project(self):
  p=store.create_project('ProtHome '+self.t)['id']
  store.project_protect(p,True)
  ungranted=store.tokens_create('Ungranted '+self.t)
  granted=store.tokens_create('Granted '+self.t)
  store.access_grant(p,granted['id'],True)
  uh={'Authorization':'Bearer '+ungranted['token']}
  gh={'Authorization':'Bearer '+granted['token']}
  r1=self.rpc(uh,'home_claim',project_id=p)
  self.assertEqual(r1.status_code,403,r1.text)
  self.assertIn('protected',r1.text)
  r2=self.rpc(uh,'home_release',project_id=p)
  self.assertEqual(r2.status_code,403,r2.text)
  self.ok(self.rpc(gh,'home_claim',project_id=p))
  self.ok(self.rpc(gh,'home_release',project_id=p))

 def test_multiuser_viewer_cannot_upload_blobs_without_project_id(self):
  store.hub_mode_set('multi')
  viewer=store.person_add('Viewer '+self.t,'viewer')
  vk=store.tokens_create('ViewerPC '+self.t,user=viewer['id'])
  vh={'Authorization':'Bearer '+vk['token']}
  p=store.create_project('ViewProj '+self.t)['id']
  store.project_member_set(p,viewer['id'],'viewer')
  data=b'viewer-blocked-'+self.t.encode(); h=sha(data)
  self.assertEqual(self.http.put(f'/api/blob/{h}',headers=vh,content=data).status_code,403)
  self.assertEqual(self.rpc(vh,'upload_part',hash=h,part=0,parts=1,content_base64=enc(data)).status_code,403)
  self.assertEqual(self.rpc(vh,'blob_finish',hash=h).status_code,403)

 def test_security_admin_preflight_blocks_legal_hold_and_approval_rules_on_admins_and_hub_keys(self):
  store.hub_mode_set('multi')
  sec=store.person_add('SecAdm '+self.t,'member')
  coown=store.person_add('CoOwn '+self.t,'maintainer')
  member=store.person_add('RegMem '+self.t,'member')
  store.admin_role_set(sec['id'],'security')
  store.admin_role_set(coown['id'],'owner')
  hub_key=store.tokens_create('HubOwnKey '+self.t)
  mem_key=store.tokens_create('MemKey '+self.t,user=member['id'])
  _lc._put('portal_login',{'on':True})
  raw_sess,_=store.sso_session_create(sec['id'],'idp-p1-'+self.t)
  sec_h={'Cookie':f'{_pl.COOKIE}={raw_sess}','X-AI-Request':'1','Origin':store.ORIGIN}
  # Blocked: legal hold on CoOwner, deploy rule on CoOwner, review_trust on hub account key
  r1=self.rpc(sec_h,'legal_hold_place',scope='person',target=coown['id'],reason='nope')
  self.assertEqual(r1.status_code,403,r1.text)
  r2=self.rpc(sec_h,'approval_rule_set',kind='deploys',mode='approve',person=coown['id'])
  self.assertEqual(r2.status_code,403,r2.text)
  r3=self.rpc(sec_h,'approval_rule_set',kind='review_trust',mode='trusted',key=hub_key['id'])
  self.assertEqual(r3.status_code,403,r3.text)
  # Allowed: non-admin person/key, and Bug #12 portal_look for narrower admins
  self.ok(self.rpc(sec_h,'approval_rule_set',kind='deploys',mode='approve',person=member['id']))
  self.ok(self.rpc(sec_h,'approval_rule_set',kind='review_trust',mode='trusted',key=mem_key['id']))
  self.assertIn('look',self.ok(self.rpc(sec_h,'portal_look')))
  store.approval_rule_set('deploys','',person=member['id'])
  store.approval_rule_set('review_trust','',key=mem_key['id'])

 def test_prompt_handoff_reply_blocked_under_read_only_stop_and_cross_person_handoff_report_blocked(self):
  store.hub_mode_set('multi')
  alice=store.person_add('AliceHR '+self.t,'member')
  bob=store.person_add('BobHR '+self.t,'member')
  ak=store.tokens_create('AliceHR '+self.t,user=alice['id'])
  bk=store.tokens_create('BobHR '+self.t,user=bob['id'])
  dev=store.tokens_create('PlainDev '+self.t)
  ah={'Authorization':'Bearer '+ak['token']}
  bh={'Authorization':'Bearer '+bk['token']}
  dh={'Authorization':'Bearer '+dev['token']}
  p=store.create_project('HRProj '+self.t)['id']
  save(p,{'a.txt':'1'})
  store.project_member_set(p,alice['id'],'member')
  store.project_member_set(p,bob['id'],'member')

  # Security #12a: prompt_handoff_reply refused under agents_stop(read_only)
  ph=self.ok(self.rpc(self.web,'prompt_handoff_send',prompt='work',to=dev['id']))
  store.agents_stop('read_only','incident')
  r_rep=self.rpc(dh,'prompt_handoff_reply',handoff_id=ph['id'],reply='bypass')
  self.assertEqual(r_rep.status_code,403,r_rep.text)
  self.assertIn('Guardrail:',r_rep.text)
  # Direct store call also refuses auto-claiming while stopped
  with self.assertRaisesRegex(ValueError,'stopped'):
   store.prompt_handoff_reply(dev['id'],ph['id'],'direct bypass')
  store.agents_resume()
  self.ok(self.rpc(dh,'prompt_handoff_reply',handoff_id=ph['id'],reply='ok after resume'))

  # Security #12b: cross-person handoff_report blocked by _inbox_allows
  h_alice=self.ok(self.rpc(ah,'handoff_create',project_id=p,to='',note='for alice pc'))
  r_spoof=self.rpc(bh,'handoff_report',handoff_id=h_alice['id'],state='declined',detail='spoofed')
  self.assertEqual(r_spoof.status_code,400,r_spoof.text)
  self.assertIn('No such handoff',r_spoof.text)

 def test_me_key_revocation_exempt_from_guardrails_and_client_latest_allowed_for_readonly(self):
  # Bug #9b: client_latest allowed for read-only keys
  ro=store.tokens_create('ROLatest '+self.t)
  store.key_policy(ro['id'],read_only=True,can_publish=False)
  roh={'Authorization':'Bearer '+ro['token']}
  self.ok(self.rpc(roh,'client_latest'))

  # Bug #9a: /me self-service key revocation works even with actions=[] guardrail or agents_stop(read_only)
  store.hub_mode_set('multi')
  alice=store.person_add('AliceRev '+self.t,'member')
  pc1=store.tokens_create('Lost1 '+self.t,user=alice['id'])
  pc2=store.tokens_create('Lost2 '+self.t,user=alice['id'])
  store.guardrail_person_set(alice['id'],{'actions':[]})
  _lc._put('portal_login',{'on':True})
  raw_sess,_=store.sso_session_create(alice['id'],'idp-rev-'+self.t)
  me_h={'Cookie':f'{_pl.COOKIE}={raw_sess}','X-AI-Request':'1','Origin':store.ORIGIN}
  self.ok(self.rpc(me_h,'me_key_revoke',id=pc1['id']))
  store.agents_stop('read_only','incident')
  self.ok(self.rpc(me_h,'me_keys_revoke_all',confirm=True))
  self.assertIsNone(store.token_auth(pc2['token'])[0])


class P1StatusLimitsAndSSRFTests(_ServerMixin,unittest.TestCase):
 """Security #13 and Security #24."""

 def setUp(self):
  self.t=tag()
  self._old_mode=store.teamwork_settings()['mode']
  self.addCleanup(self._cleanup)

 def _cleanup(self):
  try: store.agents_resume()
  except Exception: pass
  try: store.audit_trail_settings_set(webhook=False,syslog=False)
  except Exception: pass
  try: store.hub_mode_set(self._old_mode,confirm=True)
  except Exception: pass

 def test_hub_status_strips_alerts_and_counts_for_restricted_and_multiuser_keys(self):
  store.hub_mode_set('multi')
  bob=store.person_add('BobHS '+self.t,'member')
  bk=store.tokens_create('BobHS '+self.t,user=bob['id'])
  rk=store.tokens_create('RestrHS '+self.t)
  store.device_restrict(rk['id'],True)
  p=store.create_project('HSProj '+self.t)['id']
  store.project_member_set(p,bob['id'],'member')
  store.access_grant(p,rk['id'],True)
  bh={'Authorization':'Bearer '+bk['token']}
  rh={'Authorization':'Bearer '+rk['token']}
  store.agents_stop('read_only','secret incident detail')
  # Portal sees alerts; restricted and multi-user keys get empty alerts/warnings and no hub-wide counts
  ws=self.ok(self.rpc(self.web,'hub_status'))
  self.assertTrue(ws['alerts'])
  for h in (rh,bh):
   hs=self.ok(self.rpc(h,'hub_status'))
   self.assertEqual(hs['alerts'],[])
   self.assertEqual(hs['warnings'],[])
   self.assertEqual(hs['projects'],1)
   self.assertNotIn('devices',hs)
   self.assertNotIn('backup',hs)
   self.assertIn('version',hs)

 def test_max_file_enforced_on_hash_checkpoint_and_patch_files(self):
  p_exempt=store.create_project('ExMax '+self.t)['id']
  p_normal=store.create_project('NoMax '+self.t)['id']
  store.project_limit(p_exempt,True)
  self.addCleanup(lambda: store.project_limit(p_exempt,False))
  old_file,old_cp=store.MAX_FILE,store.MAX_CHECKPOINT
  store.MAX_FILE=1024; store.MAX_CHECKPOINT=4096
  try:
   big=b'Z'*2048; hb=sha(big)
   self.assertEqual(self.http.put(f'/api/blob/{hb}?project={p_exempt}',headers=self.web,content=big).status_code,200)
   r_cp=self.rpc(self.web,'checkpoint',project_id=p_normal,base_revision=0,summary='big hash',hashes={'big.bin':hb})
   self.assertEqual(r_cp.status_code,400,r_cp.text)
   self.assertIn('Limit:',r_cp.text)
   r_pf=self.rpc(self.web,'patch_files',project_id=p_normal,base_revision=0,summary='big patch',edits=[{'path':'big.bin','hash':hb}])
   self.assertEqual(r_pf.status_code,400,r_pf.text)
   self.assertIn('Limit:',r_pf.text)
   # Exempt project still succeeds
   self.assertEqual(self.ok(self.rpc(self.web,'checkpoint',project_id=p_exempt,base_revision=0,summary='ok',hashes={'big.bin':hb}))['revision'],1)
  finally:
   store.MAX_FILE,store.MAX_CHECKPOINT=old_file,old_cp

 def test_audit_trail_blocks_ssrf_metadata_and_unsafe_targets(self):
  bad_webhooks=[
   'https://169.254.169.254/latest/meta-data/',
   'https://[fe80::1]/hook',
   'https://127.0.0.1:8443/hook',
   'https://[::1]/hook',
   'https://localhost/hook',
   'https://10.0.0.5/hook',
   'https://192.168.1.10/hook',
   'https://siem.internal/hook',
  ]
  for url in bad_webhooks:
   with self.subTest(url=url), self.assertRaises(ValueError):
    store.audit_trail_settings_set(webhook={'url':url})
  bad_syslogs=[
   {'host':'169.254.169.254','port':514,'protocol':'udp'},
   {'host':'169.254.169.254','port':514,'protocol':'tcp'},
   {'host':'fe80::1','port':514,'protocol':'udp'},
   {'host':'0.0.0.0','port':514,'protocol':'udp'},
   {'host':'127.0.0.1','port':6379,'protocol':'tcp'},
   {'host':'localhost','port':6379,'protocol':'tcp'},
  ]
  for sl in bad_syslogs:
   with self.subTest(syslog=sl), self.assertRaises(ValueError):
    store.audit_trail_settings_set(syslog=sl)
  # Local UDP syslog forwarder and public HTTPS webhook remain allowed
  store.audit_trail_settings_set(syslog={'host':'127.0.0.1','port':5514,'protocol':'udp'},webhook={'url':'https://siem.example/in'})
  # DNS rebinding check at delivery time: if hostname resolves to metadata IP, _at_post and _at_send_syslog refuse
  fake_info=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('169.254.169.254',443))]
  with patch('socket.getaddrinfo',return_value=fake_info):
   with self.assertRaisesRegex(OSError,'refused address'):
    _at._at_post('https://siem.example/in',b'{}',{})
   with self.assertRaisesRegex(OSError,'refused address'):
    _at._at_send_syslog({'host':'logs.example','port':514,'protocol':'udp'},[b'test'])


class P1ScratchCleanupAndScopingTests(_ServerMixin,unittest.TestCase):
 """Bug #8 and Bug #17."""

 def setUp(self):
  self.t=tag()

 def test_scratch_handles_line_opcodes_none_on_repetitive_files(self):
  lines_a=[f'line_{i%120}\n' for i in range(120*90)]
  lines_b=['HEADER\n']+lines_a+['FOOTER\n']
  self.assertIsNone(store.line_opcodes(lines_a,lines_b))
  p=store.create_project('RepScratch '+self.t)['id']
  k1=store.tokens_create('RepA1 '+self.t); k2=store.tokens_create('RepA2 '+self.t)
  h1={'Authorization':'Bearer '+k1['token']}; h2={'Authorization':'Bearer '+k2['token']}
  self.ok(self.rpc(self.web,'checkpoint',project_id=p,base_revision=0,summary='seed',files={'rep.txt':enc(''.join(lines_a))}))
  self.ok(self.rpc(h1,'scratchpad_post',project_id=p,kind='intent',text='working top',paths=[{'path':'rep.txt','start_line':5,'end_line':10}],session='s1'))
  # check_interference with edits and checkpoint save must both succeed without TypeError
  ci=self.ok(self.rpc(h2,'check_interference',project_id=p,base_revision=1,edits=[{'path':'rep.txt','content':''.join(lines_b)}],session='s2'))
  self.assertIn(ci['verdict'],('conflict','changed','clear'))
  cp=self.ok(self.rpc(h2,'checkpoint',project_id=p,base_revision=1,summary='edit',files={'rep.txt':enc(''.join(lines_b))},session='s2'))
  self.assertEqual(cp['revision'],2)
  # Check _map_lines & check_interference on older base_revision too
  ci2=self.ok(self.rpc(h1,'check_interference',project_id=p,base_revision=1,paths=[{'path':'rep.txt','start_line':5,'end_line':10}],session='s1'))
  self.assertIn(ci2['verdict'],('conflict','changed'))

 def test_project_delete_and_project_data_delete_leave_no_orphans(self):
  for mode in ('project_delete','project_data_delete'):
   p=store.create_project(f'DelClean {mode} '+self.t)['id']
   store.deploy_rule_set(p,'approve')
   store.project_state_configure(p,merge='on_save')
   store.memory_save(p,'m1','val')
   store.memory_search(p,'val')
   if mode=='project_delete': store.project_delete(p,confirm=p)
   else: store.project_data_delete(p,confirm=p)
   with store.connect() as c:
    self.assertEqual(c.execute('SELECT count(*) FROM deploy_rules WHERE project=?',(p,)).fetchone()[0],0,mode)
    self.assertEqual(c.execute('SELECT count(*) FROM project_state_settings WHERE project=?',(p,)).fetchone()[0],0,mode)
    self.assertEqual(c.execute('SELECT count(*) FROM sso_members WHERE project=?',(p,)).fetchone()[0],0,mode)
    self.assertEqual(c.execute('SELECT count(*) FROM memory_marks WHERE scope=?',(p,)).fetchone()[0],0,mode)

 def test_scoped_search_tasks_and_handoffs_apply_visibility_before_limit(self):
  p_priv=store.create_project('PrivFlood '+self.t)['id']
  p_pub=store.create_project('PubMatch '+self.t)['id']
  rk=store.tokens_create('ScopedKey '+self.t)
  target=store.tokens_create('TaskTarget '+self.t)
  store.device_restrict(rk['id'],True)
  store.access_grant(p_pub,rk['id'],True)
  rh={'Authorization':'Bearer '+rk['token']}
  needle='needle'+self.t
  # Seed granted project first, then flood private project with newer items
  self.ok(self.rpc(self.web,'checkpoint',project_id=p_pub,base_revision=0,summary=needle+' pub',files={'mine.txt':enc(needle+' content')}))
  store.task_create(p_pub,target['id'],'sync','')
  store.handoff_create(target['id'],p_pub,note='pub handoff')
  priv_files={f'f{i}.txt':enc(f'{needle} priv {i}') for i in range(6)}
  self.ok(self.rpc(self.web,'checkpoint',project_id=p_priv,base_revision=0,summary=needle+' priv0',files=priv_files))
  for i in range(1,4):
   self.ok(self.rpc(self.web,'checkpoint',project_id=p_priv,base_revision=i,summary=f'{needle} priv{i}',files={'x.txt':enc(str(i))}))
   store.task_create(p_priv,target['id'],'run',f'act{i}')
   store.handoff_create(target['id'],p_priv,note=f'priv handoff {i}')
  # With small limit=1, restricted key MUST still find its granted project's matches (not truncated to [])
  sf=self.ok(self.rpc(rh,'search_files',query=needle,project_id='',limit=1))
  self.assertEqual([r['project'] for r in sf],[p_pub])
  sc=self.ok(self.rpc(rh,'search_context',query=needle,project_id='',limit=1))
  self.assertEqual([r['project'] for r in sc],[p_pub])
  tl=self.ok(self.rpc(rh,'tasks_list',project_id='',limit=1))
  self.assertEqual([r['project'] for r in tl],[p_pub])
  hl=self.ok(self.rpc(rh,'handoffs_list',project_id='',limit=1))
  self.assertEqual([r['project'] for r in hl],[p_pub])
