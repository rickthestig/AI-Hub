"""Handoffs between computers: store, reports and expiry, agent launch kinds."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class HandoffStoreTests(unittest.TestCase):
 def setUp(self):
  t=tag(); self.p=store.create_project('Handoff '+t)['id']; save(self.p,{'a.txt':'x'},'first')
  self.la,self.lb,self.lc=f'Alpha-{t}',f'Bravo-{t}',f'Charlie-{t}'; self.a,self.b,self.c=(store.tokens_create(l)['id'] for l in (self.la,self.lb,self.lc))
  self.pending=lambda d:[h['id'] for h in store.handoffs_pending(d) if h['project']==self.p]
 def test_target_by_id_and_by_label(self):
  h=store.handoff_create(self.a,self.p,self.b,'continue please','codex'); self.assertEqual((h['to_device'],h['from_device'],h['status'],h['revision']),(self.b,self.a,'pending',1))
  self.assertEqual((h['note'],h['agent'],h['from_label'],h['to_label'],h['project_name'].startswith('Handoff')),('continue please','codex',self.la,self.lb,True))
  h2=store.handoff_create(self.a,self.p,self.lb.upper()); self.assertEqual(h2['to_device'],self.b)  # labels match case-insensitively
  h3=store.handoff_create(self.a,self.p,f'  {self.lc.lower()} '); self.assertEqual(h3['to_device'],self.c)
  h4=store.handoff_create(self.a,self.p); self.assertEqual((h4['to_device'],h4['to_label']),('','any device'))
 def test_rejections(self):
  with self.assertRaisesRegex(ValueError,'No device'): store.handoff_create(self.a,self.p,'no-such-device')
  twin=f'Twin-{tag()}'; store.tokens_create(twin); store.tokens_create(twin)
  with self.assertRaisesRegex(ValueError,'Several devices'): store.handoff_create(self.a,self.p,twin)
  with self.assertRaisesRegex(ValueError,'this computer'): store.handoff_create(self.a,self.p,self.a)
  with self.assertRaisesRegex(ValueError,'this computer'): store.handoff_create(self.a,self.p,self.la.lower())
  fresh=store.create_project('No checkpoint '+tag())['id']
  with self.assertRaisesRegex(ValueError,'Nothing to hand off'): store.handoff_create(self.a,fresh,self.b)
  with self.assertRaisesRegex(ValueError,'4000'): store.handoff_create(self.a,self.p,self.b,'n'*4001)
  for bad in ('rm -rf /','a b','x'*65,'../x'):
   with self.assertRaisesRegex(ValueError,'agent',msg=bad): store.handoff_create(self.a,self.p,self.b,'',bad)
  with self.assertRaises(ValueError): store.handoff_create(self.a,self.p,5)
  with self.assertRaises(ValueError): store.handoff_create(self.a,self.p,'',['x'])
  with self.assertRaisesRegex(ValueError,'Project not found'): store.handoff_create(self.a,'nope',self.b)
  self.assertEqual(self.pending(self.b),[])  # none of the failures left a request behind
  self.assertEqual(store.handoff_create(self.a,self.p,self.b,'n'*4000)['note'],'n'*4000)  # exactly the limit is fine
 def test_a_newer_handoff_supersedes_the_pending_one(self):
  first=store.handoff_create(self.a,self.p,self.b)['id']; second=store.handoff_create(self.a,self.p,self.c)['id']
  self.assertEqual(self.pending(self.b),[]); self.assertEqual(self.pending(self.c),[second])
  self.assertEqual({h['id']:h['status'] for h in store.handoffs_list(self.p)},{first:'superseded',second:'pending'})
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.handoff_claim(self.b,first)
  other=store.create_project('Other handoff '+tag())['id']; save(other,{'a':'1'}); keep=store.handoff_create(self.a,other,self.b)['id']; store.handoff_create(self.a,self.p,self.b)  # another project's request is not affected
  self.assertIn(keep,[h['id'] for h in store.handoffs_pending(self.b)])
 def test_pending_shows_addressed_and_open_requests_but_not_your_own(self):
  to_b=store.handoff_create(self.a,self.p,self.b)['id']
  self.assertEqual(self.pending(self.b),[to_b]); self.assertEqual(self.pending(self.c),[]); self.assertEqual(self.pending(self.a),[])
  anyone=store.handoff_create(self.a,self.p)['id']  # supersedes to_b
  self.assertEqual((self.pending(self.b),self.pending(self.c),self.pending(self.a)),([anyone],[anyone],[]))
  web=store.handoff_create('web',self.p,'','from portal')  # the portal sends as "web", so every computer sees it
  self.assertEqual(web['from_label'],'Web portal'); self.assertEqual((self.pending(self.a),self.pending(self.b)),([web['id']],[web['id']]))
 def test_claim_is_exclusive_and_only_for_the_addressee(self):
  h=store.handoff_create(self.a,self.p,self.b)['id']
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.handoff_claim(self.c,h)  # not addressed to c
  with self.assertRaises(ValueError): store.handoff_claim(self.b,'nope')
  got=store.handoff_claim(self.b,h); self.assertEqual((got['status'],got['claimed_by'],got['claimed_label']),('claimed',self.b,self.lb)); self.assertEqual(self.pending(self.b),[])
  with self.assertRaises(ValueError): store.handoff_claim(self.b,h)  # a second claim fails, even by the same device
  anyone=store.handoff_create(self.a,self.p)['id']; store.handoff_claim(self.c,anyone)
  with self.assertRaises(ValueError): store.handoff_claim(self.b,anyone)
  self.assertEqual(store.handoffs_list(self.p)[0]['claimed_label'],self.lc)
 def test_claims_race_has_one_winner(self):
  h=store.handoff_create(self.a,self.p)['id']; ids=[self.b,self.c]*3
  def claim(d):
   try: store.handoff_claim(d,h); return True
   except ValueError: return False
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: self.assertEqual(sum(pool.map(claim,ids)),1)
 def test_the_sender_cannot_claim_its_own_open_handoff(self):
  # Expected behaviour: handoffs_pending leaves out the sender's own requests, so handoff_claim should refuse them too.
  # Actual (store.py handoff_claim): the UPDATE only checks to_device IN ('',device), not from_device, so the sender can claim an open handoff it sent itself.
  h=store.handoff_create(self.a,self.p)['id']
  with self.assertRaises(ValueError): store.handoff_claim(self.a,h)
 def test_cancel(self):
  h=store.handoff_create(self.a,self.p,self.b)['id']; self.assertEqual(store.handoff_cancel(h),{'cancelled':True}); self.assertEqual(self.pending(self.b),[]); self.assertEqual(store.handoffs_list(self.p)[0]['status'],'cancelled')
  with self.assertRaisesRegex(ValueError,'No such pending'): store.handoff_cancel(h)
  with self.assertRaises(ValueError): store.handoff_cancel('nope')
  with self.assertRaises(ValueError): store.handoff_claim(self.b,h)
  claimed=store.handoff_create(self.a,self.p,self.b)['id']; store.handoff_claim(self.b,claimed)
  with self.assertRaises(ValueError): store.handoff_cancel(claimed)
 def test_old_finished_handoffs_are_dropped_but_pending_ones_stay(self):
  old=store.handoff_create(self.a,self.p,self.b)['id']; store.handoff_create(self.a,self.p,self.c)  # the first becomes superseded
  with store.connect() as c: c.execute('UPDATE handoffs SET created=? WHERE id=?',(time.time()-40*86400,old))
  store.handoff_create(self.a,self.p,self.b); self.assertNotIn(old,[h['id'] for h in store.handoffs_list(self.p)])
class HandoffReportTests(unittest.TestCase):
 def setUp(self):
  t=tag(); self.p=store.create_project('Report '+t)['id']; save(self.p,{'a.txt':'x'},'first')
  self.la,self.lb,self.lc=f'Ra-{t}',f'Rb-{t}',f'Rc-{t}'; self.a,self.b,self.c=(store.tokens_create(l)['id'] for l in (self.la,self.lb,self.lc))
  self.mine=lambda d,h:[x for x in store.handoffs_pending(d) if x['id']==h]
 def raw(self,h):
  with store.connect() as c: return c.execute('SELECT status FROM handoffs WHERE id=?',(h,)).fetchone()[0]
 def age(self,h,days):
  with store.connect() as c: c.execute('UPDATE handoffs SET created=? WHERE id=?',(time.time()-days*86400,h))
 def test_the_addressed_client_reports_and_the_sender_reads_it(self):
  h=store.handoff_create(self.a,self.p,self.b)['id']
  for who,hid in ((self.a,h),(self.c,h),(self.b,'nope'),('web',h)):  # the sender itself, a client it was not addressed to, an unknown handoff
   with self.assertRaisesRegex(ValueError,'No such handoff'): store.handoff_report(who,hid,'shown')
  for bad in ('seen','','OPENED',None):
   with self.assertRaisesRegex(ValueError,'state must be'): store.handoff_report(self.b,h,bad)
  self.assertEqual((self.mine(self.b,h)[0]['my_state'],self.mine(self.b,h)[0]['reports'],store.handoffs_sent(self.a)[0]['progress']),('',[],''))
  self.assertEqual(store.handoff_report(self.b,h,'shown'),{'reported':True}); self.assertEqual(self.mine(self.b,h)[0]['my_state'],'shown')
  store.handoff_report(self.b,h,'declined','not now'); self.assertEqual(self.mine(self.b,h)[0]['my_state'],'declined')
  sent=store.handoffs_sent(self.a); self.assertEqual([x['id'] for x in sent],[h]); s=sent[0]
  self.assertEqual((s['status'],s['progress'],[(r['state'],r['detail'],r['device'],r['label']) for r in s['reports']]),('pending','declined',[('shown','',self.b,self.lb),('declined','not now',self.b,self.lb)]))
  self.assertEqual((store.handoffs_sent(self.b),store.handoffs_sent(self.c)),([],[]))
  store.handoff_claim(self.b,h); store.handoff_report(self.b,h,'opened','codex (desktop)')  # the claimer still reports once it is no longer pending
  with self.assertRaisesRegex(ValueError,'No such handoff'): store.handoff_report(self.c,h,'opened')
  store.handoff_report(self.b,h,'failed','e'*2000)
  listed=store.handoffs_list(self.p)[0]; self.assertEqual((listed['id'],listed['status'],listed['progress'],[r['state'] for r in listed['reports']]),(h,'claimed','failed',['shown','declined','opened','failed']))
  self.assertEqual(listed['reports'][2]['detail'],'codex (desktop)'); self.assertLessEqual(len(listed['reports'][3]['detail']),501)
  self.assertEqual(store.handoffs_sent(self.a)[0]['progress'],'failed')
 def test_my_state_is_per_client_and_an_open_handoff_takes_reports_from_any_receiver(self):
  h=store.handoff_create(self.a,self.p)['id']; store.handoff_report(self.b,h,'shown')
  self.assertEqual((self.mine(self.b,h)[0]['my_state'],self.mine(self.c,h)[0]['my_state']),('shown',''))
  store.handoff_report(self.c,h,'declined'); self.assertEqual((self.mine(self.b,h)[0]['my_state'],self.mine(self.c,h)[0]['my_state']),('shown','declined'))
  self.assertEqual([(r['label'],r['state']) for r in self.mine(self.b,h)[0]['reports']],[(self.lb,'shown'),(self.lc,'declined')])
  store.handoff_claim(self.c,h); store.handoff_report(self.c,h,'opened'); self.assertEqual(store.handoffs_sent(self.a)[0]['progress'],'opened')
 def test_reports_from_each_client_of_the_addressed_computer(self):
  m=os.urandom(6); pc='pc-'+sha(m)[:12]; ids=[]
  for n in (1,2):
   t=store.tokens_create(f'pcrep{n}-{m.hex()}'); store.token_auth(t['token'],sha(m)); store.device_enroll(t['id'],{'hostname':'rep-'+m.hex()}); ids.append(t['id'])
  h=store.handoff_create(self.a,self.p,pc)['id']; store.handoff_report(ids[0],h,'shown'); store.handoff_report(ids[1],h,'declined')
  self.assertEqual([self.mine(d,h)[0]['my_state'] for d in ids],['shown','declined'])
  with self.assertRaises(ValueError): store.handoff_report(self.b,h,'shown')  # another computer
 def test_sent_lists_only_the_senders_handoffs_newest_first(self):
  q=store.create_project('Report other '+tag())['id']; save(q,{'a':'1'})
  first=store.handoff_create(self.a,self.p,self.b)['id']; second=store.handoff_create(self.a,q,self.c)['id']; third=store.handoff_create(self.a,self.p,self.c)['id']; store.handoff_create(self.b,q,self.c)
  self.assertEqual([(x['id'],x['status']) for x in store.handoffs_sent(self.a)],[(third,'pending'),(second,'superseded'),(first,'superseded')])
  self.assertEqual([x['id'] for x in store.handoffs_sent(self.a,1)],[third]); self.assertEqual(len(store.handoffs_sent(self.b)),1)
 def test_an_unanswered_handoff_expires(self):
  h=store.handoff_create(self.a,self.p,self.b)['id']; self.age(h,store.HANDOFF_DAYS-0.5); self.assertEqual([x['status'] for x in self.mine(self.b,h)],['pending'])  # not yet
  self.age(h,store.HANDOFF_DAYS+0.5); self.assertEqual(self.mine(self.b,h),[])
  with self.assertRaisesRegex(ValueError,'no longer waiting'): store.handoff_claim(self.b,h)
  self.assertEqual((store.handoffs_list(self.p)[0]['status'],store.handoffs_sent(self.a)[0]['status'],self.raw(h)),('expired','expired','pending'))  # shown as expired; reading does not write
  q=store.create_project('Expiry other '+tag())['id']; save(q,{'a':'1'}); store.handoff_create(self.c,q,self.b)
  self.assertEqual(self.raw(h),'expired'); self.assertEqual(store.handoffs_list(self.p)[0]['status'],'expired')  # the next handoff_create marks it
  with self.assertRaises(ValueError): store.handoff_claim(self.b,h)
  with self.assertRaisesRegex(ValueError,'No such pending'): store.handoff_cancel(h)
 def test_an_expired_handoff_replaced_in_its_own_project_stays_expired(self):
  h=store.handoff_create(self.a,self.p,self.b)['id']; self.age(h,store.HANDOFF_DAYS+1); new=store.handoff_create(self.a,self.p,self.b)['id']
  self.assertEqual({x['id']:x['status'] for x in store.handoffs_list(self.p)},{h:'expired',new:'pending'}); self.assertEqual([x['id'] for x in store.handoffs_pending(self.b) if x['project']==self.p],[new])
 def test_a_finished_handoff_takes_no_more_reports(self):
  for finish,status in ((lambda h:store.handoff_cancel(h),'cancelled'),(lambda h:store.handoff_create(self.a,self.p,self.b),'superseded'),(lambda h:self.age(h,store.HANDOFF_DAYS+1),'expired')):
   h=store.handoff_create(self.a,self.p,self.b)['id']; store.handoff_report(self.b,h,'shown'); finish(h)
   with self.assertRaisesRegex(ValueError,f'was {status}: it takes no more reports',msg=status): store.handoff_report(self.b,h,'declined')
   self.assertEqual([r['state'] for r in store.handoffs_sent(self.a)[[x['id'] for x in store.handoffs_sent(self.a,50)].index(h)]['reports']],['shown'])
  h=store.handoff_create(self.a,self.p)['id']; store.handoff_report(self.c,h,'shown'); store.handoff_claim(self.b,h)
  with self.assertRaisesRegex(ValueError,'No such handoff'): store.handoff_report(self.c,h,'declined')   # once claimed, only the claimer reports
  for state in ('running','done'): store.handoff_report(self.b,h,state,'codex')
  with self.assertRaisesRegex(ValueError,'is done: it takes no more reports'): store.handoff_report(self.b,h,'failed')
  self.assertEqual(store.handoffs_sent(self.a)[0]['progress'],'done')
  self.assertIn('expired',store.handoffs_list.__doc__)
class AgentLaunchTests(unittest.TestCase):
 def client(self,label,machine,info):
  t=store.tokens_create(label); store.token_auth(t['token'],sha(machine)); return t['id'],store.device_enroll(t['id'],info)
 def test_agents_report_how_they_open_and_a_handoff_warns_about_a_missing_one(self):
  m,n=os.urandom(6),os.urandom(6); host='launch-'+m.hex(); pc='pc-'+sha(m)[:12]
  a,ra=self.client('La '+host,m,{'hostname':host,'agents':'codex:desktop,opencode:terminal'}); b,_=self.client('Lb '+host,n,{'hostname':'bare-'+host,'agents':'codex,claude'}); e,_=self.client('Le '+host,os.urandom(6),{'hostname':'none-'+host})
  self.assertEqual([(c['agents'],c['launch']) for c in ra['computer']['clients'] if c['id']==a],[(['codex','opencode'],{'codex':'desktop','opencode':'terminal'})])
  clients={c['id']:c for g in store.computers_list() for c in g['clients']}
  self.assertEqual((clients[a]['agents'],clients[a]['launch']),(['codex','opencode'],{'codex':'desktop','opencode':'terminal'}))
  self.assertEqual((clients[b]['agents'],clients[b]['launch']),(['codex','claude'],{})); self.assertEqual((clients[e]['agents'],clients[e]['launch']),([],{}))
  s=store.tokens_create('Ls '+host)['id']; p=store.create_project('Launch '+host)['id']; save(p,{'a':'1'})
  for to in (a,pc,host):
   w=store.handoff_create(s,p,to,'','claude'); self.assertIn('claude',w['warning'],to); self.assertIn('codex, opencode',w['warning']); self.assertEqual((w['status'],w['agent']),('pending','claude'))  # a hint: the handoff is still made
   for present in ('codex','opencode',''): self.assertNotIn('warning',store.handoff_create(s,p,to,'',present),(to,present))
  self.assertNotIn('warning',store.handoff_create(s,p,b,'','claude')); self.assertIn('warning',store.handoff_create(s,p,b,'','opencode'))
  self.assertNotIn('warning',store.handoff_create(s,p,e,'','claude')); self.assertNotIn('warning',store.handoff_create(s,p,'','','claude'))  # nothing reported, or no target: nothing to compare with
  self.assertNotIn('warning',json.dumps(store.handoffs_list(p)))
