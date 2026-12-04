"""Skill and memory review before sync (hub 1.52.0; hubstore/review_rules.py, hubstore/reviews.py, docs/pending/ai-context-content-review.md):
a new skill version or a change to a hub-wide memory can wait for a yes in the approvals inbox, with its diff, and reaches no other project or
computer until someone approves it. One person's hub: off by default, or all (every key but the trusted ones). A hub for more than one person:
others by default (members propose, hub maintainers and the owner publish, viewers stay refused). Who decides, the alert, the rules over RPC."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
import hubstore.reviews as rv
import hubstore.review_rules as rr
import hubstore.approvals as ap
from hubstore import access, admins
from hubstore.policy import Forbidden
from hubweb import operations, sso_ops
from hub_tests.policy_cases import _PolicyCase
from hub_tests.skill_fixtures import skill_files
from hub_tests.teamwork_users_cases import UsersBase
from hub_tests.sso_cases import SSOBase
__all__=['ContentReviewTests','ContentReviewRpcTests','ContentReviewTeamTests','ContentReviewSSOTests']

def clean():
 with store.connect() as c: c.execute("DELETE FROM meta WHERE key='content_review'"); c.execute('DELETE FROM content_reviews')
def items(kind=None): return [i for i in store.approvals_inbox()['waiting'] if i['kind'] in ('skill','memory') and (kind is None or i['kind']==kind)]
def item(name):
 [i]=[i for i in items() if i['name']==name]; return i
def hub_memory(name):
 with store.connect() as c: r=c.execute('SELECT body,author FROM hub_memories WHERE name=?',(name,)).fetchone()
 return tuple(r) if r else None
def author(name):
 with store.connect() as c: return c.execute('SELECT author FROM skill_versions WHERE name=? ORDER BY version DESC LIMIT 1',(name,)).fetchone()[0]
def key(label='rev'): return store.tokens_create(label+'-'+tag())
def skill(name,note='Use the helper.',extra=None):
 f=skill_files(name,'Checks content review before sync. Use in review tests.',extra=extra); f['SKILL.md']=f['SKILL.md'].replace('Use the helper.',note); return f

class ContentReviewTests(unittest.TestCase):
 """One person's hub, straight through the store."""
 def tearDown(self): clean()
 def test_off_by_default_on_a_one_person_hub(self):
  with store.connect() as c: v=rr.review_settings_view(c)
  self.assertEqual((v['skills'],v['memories'],v['choices'],v['trusted'],v['waiting']),('off','off',['off','all'],[],0))
  with self.assertRaisesRegex(ValueError,'more than one person'): store.approval_rule_set('skills','others')
  with self.assertRaisesRegex(ValueError,'off, others or all'): store.approval_rule_set('memories','sometimes')
  k=key(); n='rev-off-'+tag()
  self.assertEqual(store.skill_publish(n,skill(n),'first',k['id'])['version'],1)   # as before 1.52.0
  self.assertEqual(store.memory_save('',n,'plain',hub_wide=True,author=k['id']),{'saved':True,'hub_wide':True})
  self.assertEqual(items(),[])
 def test_all_makes_every_key_wait_except_the_portal_and_trusted_keys(self):
  k=key(); t=key('trusted'); n='rev-all-'+tag()
  store.skill_publish(n,skill(n),'v1','web')
  self.assertEqual(store.approval_rule_set('skills','all')['content']['skills'],'all')
  got=store.skill_publish(n,skill(n,'Use the helper twice.'),'v2',k['id'])
  self.assertTrue(got['waiting']); self.assertEqual((got['latest'],got['files'],got['replaced']),(1,1,False)); self.assertTrue(got['review'].startswith('skill:'))
  self.assertIn('Settings, Approvals',got['message'])
  self.assertEqual(store.skill_get(n)['version'],1)   # nothing published yet
  i=item(n)
  self.assertEqual((i['id'],i['kind'],i['project'],i['project_name'],i['what'],i['summary'],i['stale'],i['decide']),
                   (got['review'],'skill','','Skill store',f'publish version 2 of the skill {n}','v2',False,['approve','decline']))
  self.assertTrue(i['asked_by'].startswith('rev-')); self.assertNotIn(k['id'],json.dumps(i))   # the key's name, never its id
  self.assertEqual(store.skill_publish(n,skill(n,'Straight from the portal.'),'v2 web','web')['version'],2)   # the portal never waits
  store.approval_rule_set('review_trust','trusted',key=t['id'])
  self.assertEqual(store.skill_publish(n,skill(n,'From a trusted key.'),'v3',t['id'])['version'],3)
  with store.connect() as c: self.assertEqual([x['id'] for x in rr.review_settings_view(c)['trusted']],[t['id']])
  store.approval_rule_set('review_trust','',key=t['id'])
  self.assertTrue(store.skill_publish(n,skill(n,'Trusted no more.'),'v4',t['id'])['waiting'])
  with self.assertRaisesRegex(ValueError,'Unknown key'): store.approval_rule_set('review_trust','trusted',key='nope-'+tag())
  with self.assertRaisesRegex(ValueError,'trusted, or empty'): store.approval_rule_set('review_trust','yes',key=t['id'])
  with self.assertRaisesRegex(ValueError,'one rule for the whole hub'): store.approval_rule_set('skills','all',project_id='x')
  with self.assertRaisesRegex(ValueError,'only for review_trust'): store.approval_rule_set('skills','all',key=t['id'])
 def test_a_yes_publishes_as_the_proposer_and_a_no_drops_it(self):
  k=key(); n='rev-yes-'+tag(); m='rev-no-'+tag()
  store.approval_rule_set('skills','all')
  a=store.skill_publish(n,skill(n),'brand new',k['id']); b=store.skill_publish(m,skill(m),'never',k['id'])
  self.assertEqual(item(n)['what'],f'publish the new skill {n}')
  with self.assertRaisesRegex(ValueError,'Skill not found|not found|No skill'): store.skill_get(n)
  self.assertFalse([s for s in store.skill_search(n) if s['name']==n])   # not found while it waits
  done=store.approval_approve(a['review'])
  self.assertEqual((done['decision'],done['kind'],done['version']),('approved','skill',1))
  self.assertEqual((store.skill_get(n)['version'],author(n)),(1,k['id']))
  self.assertEqual([s['name'] for s in store.skill_search(n) if s['name']==n],[n])
  self.assertEqual(store.approval_decline(b['review'])['decision'],'declined')
  with self.assertRaises(ValueError): store.skill_get(m)
  decided={d['item']:d for d in store.approvals_inbox()['decided']}
  self.assertEqual((decided[a['review']]['decision'],decided[b['review']]['decision']),('approved','declined'))
  self.assertEqual(decided[a['review']]['decided_by'],'You (portal)')
  with self.assertRaisesRegex(ValueError,'No such request'): store.approval_approve(a['review'])
  with self.assertRaisesRegex(ValueError,'No such request'): store.approval_decline('memory:'+a['review'].split(':')[1])   # the wrong kind
  self.assertEqual(items(),[])
 def test_proposing_again_replaces_and_the_same_text_is_unchanged(self):
  k=key(); n='rev-again-'+tag()
  store.skill_publish(n,skill(n),'v1','web'); store.approval_rule_set('skills','all')
  first=store.skill_publish(n,skill(n,'One.'),'one',k['id']); second=store.skill_publish(n,skill(n,'Two.'),'two',k['id'])
  self.assertEqual((second['review'],second['replaced']),(first['review'],True)); self.assertIn('replaced your earlier',second['message'])
  [i]=items(); self.assertEqual(i['summary'],'two')
  other=key(); self.assertNotEqual(store.skill_publish(n,skill(n,'Three.'),'three',other['id'])['review'],first['review'])   # another key's change waits beside it
  self.assertEqual(len(items()),2)
  self.assertEqual(store.skill_publish(n,skill(n),'same as v1',k['id']),{'name':n,'version':1,'unchanged':True})
  store.approval_rule_set('memories','all')
  with unittest.mock.patch.object(rr,'MAX_PER_KEY',1):
   with self.assertRaisesRegex(ValueError,'already has 1 skill and memory change'): store.memory_save('','rev-limit-'+tag(),'x',hub_wide=True,author=k['id'])
  with unittest.mock.patch.object(rr,'MAX_WAITING',2):
   with self.assertRaisesRegex(ValueError,'2 skill and memory changes already wait'): store.memory_save('','rev-full-'+tag(),'x',hub_wide=True,author=key()['id'])
 def test_hub_wide_memories_wait_project_memories_never(self):
  k=key(); n='rev-mem-'+tag(); p=store.create_project('Review mem '+tag())['id']
  store.memory_save('',n,'the old text',hub_wide=True,author='web')
  store.approval_rule_set('memories','all')
  got=store.memory_save('',n,'the new text',hub_wide=True,author=k['id'])
  self.assertEqual((got['saved'],got['waiting'],got['hub_wide']),(False,True,True))
  self.assertEqual(hub_memory(n),('the old text','web'))
  self.assertFalse([m for m in store.memory_search('','the new text') if m['name']==n])   # not in a search or a brief while it waits
  self.assertEqual(store.memory_save('',n,'the old text',hub_wide=True,author=k['id'])['unchanged'],True)
  i=item(n); self.assertEqual((i['what'],i['project_name'],i['stale'],i['exists']),(f'change the hub-wide memory {n}','Hub-wide memories',False,True))
  self.assertEqual(store.memory_save(p,n,'project text',author=k['id']),{'saved':True,'hub_wide':False})   # a project memory never waits
  store.approval_approve(i['id'])
  self.assertEqual(hub_memory(n),('the new text',k['id']))
  gone=store.memory_delete('',n,hub_wide=True,author=k['id'])
  self.assertEqual((gone['deleted'],gone['waiting']),(False,True)); self.assertEqual(hub_memory(n)[0],'the new text')
  self.assertEqual(item(n)['what'],f'delete the hub-wide memory {n}')
  with self.assertRaisesRegex(ValueError,'Memory not found'): store.memory_delete('','rev-none-'+tag(),hub_wide=True,author=k['id'])
  store.approval_decline(item(n)['id']); self.assertEqual(hub_memory(n)[0],'the new text')
  store.approval_approve(store.memory_delete('',n,hub_wide=True,author=k['id'])['review'])
  self.assertIsNone(hub_memory(n))
  new=store.memory_save('',n,'back again',hub_wide=True,author=k['id']); self.assertEqual(item(n)['what'],f'add the hub-wide memory {n}')
  store.approval_approve(new['review']); self.assertEqual(hub_memory(n),('back again',k['id']))
  self.assertEqual(store.memory_delete(p,n,author=k['id']),{'deleted':True})
 def test_the_diff_shows_exactly_what_a_yes_would_change(self):
  k=key(); n='rev-diff-'+tag()
  store.skill_publish(n,skill(n,extra={'old.py':'print(0)\n','same.md':'kept\n'}),'v1','web'); store.approval_rule_set('skills','all')
  got=store.skill_publish(n,skill(n,'Use the helper twice.',extra={'helper.py':'print(1)\n','same.md':'kept\n'}),'adds a helper',k['id'])
  d=store.review_diff(got['review'])
  self.assertEqual((d['added'],d['removed'],d['changed'],d['unchanged'],d['changelog'],d['stale']),(['helper.py'],['old.py'],['SKILL.md'],1,'adds a helper',False))
  f={x['path']:x for x in d['files']}
  self.assertIn('-Use the helper.',f['SKILL.md']['diff']); self.assertIn('+Use the helper twice.',f['SKILL.md']['diff'])
  self.assertIn('+print(1)',f['helper.py']['diff']); self.assertEqual(f['old.py']['status'],'removed'); self.assertFalse(f['SKILL.md']['truncated'])
  store.skill_publish(n,skill(n,'Someone else changed it.',extra={'old.py':'print(0)\n','same.md':'kept\n'}),'v2','web')
  d=store.review_diff(got['review'])
  self.assertTrue(d['stale']); self.assertEqual((d['based_on'],d['latest'],d['what']),(1,2,f'publish version 3 of the skill {n}'))
  self.assertIn('-Someone else changed it.',{x['path']:x for x in d['files']}['SKILL.md']['diff'])   # against what is there now
  with unittest.mock.patch.object(rv,'DIFF_MAX_LINES',3): self.assertTrue(store.review_diff(got['review'])['files'][0]['truncated'])
  m='rev-mdiff-'+tag(); store.memory_save('',m,'line one\nline two\n',hub_wide=True,author='web'); store.approval_rule_set('memories','all')
  w=store.memory_save('',m,'line one\nline 2\n',hub_wide=True,author=k['id'])
  d=store.review_diff(w['review']); self.assertEqual((d['changed'],d['stale']),([m],False)); self.assertIn('+line 2',d['files'][0]['diff'])
  store.memory_save('',m,'changed meanwhile\n',hub_wide=True,author='web')
  self.assertTrue(store.review_diff(w['review'])['stale']); self.assertTrue(item(m)['stale'])
  for bad in ('',':x','deploy:1','skill:','memory:nope'):
   with self.assertRaisesRegex(ValueError,'skill or memory change|No such request'): store.review_diff(bad)
 def test_skill_sync_delivers_only_approved_versions(self):
  k=key(); pc=key('pc'); n='rev-sync-'+tag()
  store.skill_publish(n,skill(n),'v1','web'); store.skill_subscribe(pc['id'],'skill',n)
  [s]=[x for x in store.skill_sync(pc['id'])['skills'] if x['name']==n]; self.assertEqual(s['version'],1)
  store.approval_rule_set('skills','all')
  got=store.skill_publish(n,skill(n,'Newer.'),'v2',k['id'])
  [s]=[x for x in store.skill_sync(pc['id'],{n:1})['skills'] if x['name']==n]; self.assertEqual((s['version'],s.get('changed')),(1,None))
  store.approval_approve(got['review'])
  [s]=[x for x in store.skill_sync(pc['id'],{n:1})['skills'] if x['name']==n]
  self.assertEqual((s['version'],s['changed']),(2,True)); self.assertIn('Newer.',s['files']['SKILL.md'])
 def test_the_alert_names_who_and_what_never_the_text(self):
  k=key(); n='rev-alert-'+tag(); sent=[]
  store.approval_rule_set('skills','all'); store.approval_rule_set('memories','all')
  with unittest.mock.patch.object(rv,'notify_wanted',return_value=True),unittest.mock.patch.object(rv,'notify_event',side_effect=lambda *a,**kw:sent.append((a,kw))):
   store.skill_publish(n,skill(n,'secret-ish body words'),'v1',k['id'])
   store.skill_publish(n,skill(n,'again'),'v1',k['id'])   # replaces quietly
   store.memory_save('',n,'memory body words',hub_wide=True,author=k['id'])
  self.assertEqual([(a[0],a[1]) for a,kw in sent],[('approvals',f'Skill waits for your yes: {n}'),('approvals',f'Memory change waits for your yes: {n}')])
  self.assertNotIn('body words',json.dumps([a for a,kw in sent])); self.assertTrue(sent[0][0][2].startswith('rev-'))
  with unittest.mock.patch.object(rv,'notify_wanted',return_value=False),unittest.mock.patch.object(rv,'notify_event') as ev:
   store.memory_save('','rev-quiet-'+tag(),'x',hub_wide=True,author=k['id']); ev.assert_not_called()
 def test_wiring(self):
  names=[m.__name__.split('.')[-1] for m in store.MODULES]
  self.assertLess(names.index('review_rules'),names.index('memory')); self.assertLess(names.index('review_rules'),names.index('skills'))
  self.assertGreater(names.index('reviews'),max(names.index(x) for x in ('approvals','skills','memory','notify_send')))
  self.assertIn('skill',ap.KINDS); self.assertIn('memory',ap.KINDS)
  self.assertIs(operations.ADMIN['review_diff'],store.review_diff); self.assertIn('review_diff',operations.UNAUDITED)
  self.assertIn('review_diff',admins.ROLE_OPS['auditor']); self.assertIn('me_review_diff',access.READ_OPS)
  self.assertIn('me_review_diff',sso_ops.PERSON); self.assertIn('me_review_diff',sso_ops.PERSON_READS)
  self.assertIn(rv.alert_review_waiting,rr.REVIEW_HOOKS); self.assertEqual(rr.REVIEW_HOOKS.count(rv.alert_review_waiting),1)

class ContentReviewRpcTests(_PolicyCase):
 """The rules and the inbox over /api/rpc: the portal decides, a key only proposes."""
 def tearDown(self): super().tearDown(); clean()
 def test_rules_and_decisions_over_rpc(self):
  a,ha=self.key(); n='rev-rpc-'+tag()
  s=self.ok(self.rpc(self.web,'approval_rule_set',kind='skills',mode='all'))['content']
  self.assertEqual((s['skills'],s['memories']),('all','off')); self.assertIn(a,[x['id'] for x in s['keys']])
  self.assertFalse([x for x in s['keys'] if x['id'].startswith('ps_')])
  self.assertEqual(self.rpc(self.web,'approval_rule_set',kind='skills',mode='others').status_code,400)
  for op in ('approval_rule_set','review_diff','approval_approve','approvals_inbox'):
   self.assertEqual(self.rpc(ha,op,kind='skills',mode='off').json()['error'],'Unknown operation',op)
  got=self.ok(self.rpc(ha,'skill_publish',name=n,files=skill(n),changelog='over rpc'))
  self.assertTrue(got['waiting'])
  d=self.ok(self.rpc(self.web,'review_diff',id=got['review'])); self.assertEqual(d['added'],['SKILL.md'])
  self.assertEqual(self.ok(self.rpc(self.web,'approvals_settings'))['content']['waiting'],1)
  done=self.ok(self.rpc(self.web,'approval_approve',id=got['review']))
  self.assertEqual((done['decision'],done['version']),('approved',1)); self.assertEqual(author(n),a)
  self.assertEqual(store.audit_trail_list(op='approval_approve',limit=5)['entries'][0]['outcome'],'ok')
  self.ok(self.rpc(self.web,'approval_rule_set',kind='memories',mode='all'))
  m='rev-rpc-mem-'+tag()
  w=self.ok(self.rpc(ha,'memory_save',project_id='',name=m,body='from a key',hub_wide=True)); self.assertTrue(w['waiting'])
  self.ok(self.rpc(self.web,'memory_save',project_id='',name=m,body='from the portal',hub_wide=True))   # the portal never waits
  self.assertEqual(hub_memory(m),('from the portal','web'))
  x=self.ok(self.rpc(ha,'memory_delete',project_id='',name=m,hub_wide=True))   # the hub names the writer of a delete too
  self.assertEqual((x['waiting'],x['review'],x['replaced']),(True,w['review'],True))   # the key's newer change to the memory replaced its save
  self.assertEqual(hub_memory(m)[0],'from the portal'); self.assertEqual(item(m)['action'],'delete')
  self.ok(self.rpc(self.web,'approval_decline',id=x['review']))
  self.ok(self.rpc(self.web,'approval_rule_set',kind='review_trust',mode='trusted',key=a))
  self.assertEqual(self.ok(self.rpc(ha,'memory_delete',project_id='',name=m,hub_wide=True)),{'deleted':True})
 def test_the_mcp_delete_records_the_calling_key(self):
  try: from hubweb import mcp_tools
  except Exception as e: self.skipTest(f'no MCP library here: {e}')
  a,_=self.key(); m='rev-mcp-'+tag()
  store.memory_save('',m,'kept',hub_wide=True,author='web'); store.approval_rule_set('memories','all')
  with unittest.mock.patch.object(mcp_tools,'_caller',return_value=a):
   got=mcp_tools.memory_delete('',m,hub_wide=True)
  self.assertTrue(got['waiting']); self.assertEqual(item(m)['what'],f'delete the hub-wide memory {m}'); self.assertEqual(hub_memory(m)[0],'kept')

class ContentReviewTeamTests(UsersBase):
 """A hub for more than one person: members propose, hub maintainers and the owner publish, viewers stay refused."""
 def tearDown(self):
  clean()
  with store.connect() as c: c.execute("DELETE FROM approval_rules")
  super().tearDown()
 def test_members_propose_maintainers_and_the_owner_publish(self):
  with store.connect() as c: v=rr.review_settings_view(c)
  self.assertEqual((v['skills'],v['memories'],v['choices']),('others','others',['off','others','all']))
  n='rev-team-'+self.t
  self.ok(self.s,'skill_publish',name=n); self.no(self.v,'skill_publish','only the owner and maintainers',name=n)
  self.no(self.v,'memory_delete','hub-wide memories',project_id='',name=n,hub_wide=True)
  got=store.skill_publish(n,skill(n),'from sam',self.s); self.assertTrue(got['waiting'])
  self.assertIn(self.sam['name'],item(n)['asked_by'])
  self.assertEqual(store.skill_publish(n+'-m',skill(n+'-m'),'from mia',self.m)['version'],1)   # a hub maintainer publishes at once
  self.assertEqual(store.skill_publish(n+'-o',skill(n+'-o'),'from the owner',self.o)['version'],1)   # so do the owner's own keys
  self.assertTrue(store.memory_save('',n,'sam says',hub_wide=True,author=self.s)['waiting'])
  self.assertEqual(store.memory_save('',n+'-m','mia says',hub_wide=True,author=self.m)['saved'],True)
  store.approval_rule_set('skills','all')
  self.assertTrue(store.skill_publish(n+'-m',skill(n+'-m','Mia again.'),'mia waits now',self.m)['waiting'])
  store.hub_mode_set('single',confirm=True)
  with store.connect() as c: self.assertEqual((rr.review_mode(c,'skills'),rr.review_mode(c,'memories')),('all','off'))   # others means nothing on a one-person hub
 def test_hub_maintainers_decide_other_peoples_changes_never_their_own(self):
  n='rev-mine-'+self.t
  got=store.skill_publish(n,skill(n),'from sam',self.s)
  self.assertFalse(store.approvals_mine(self.m)['allowed'])   # the owner decides alone until approvals_by is maintainers
  store.approval_rule_set('approvals_by','maintainers')
  mine=store.approvals_mine(self.m); self.assertTrue(mine['allowed'])
  self.assertEqual([i['id'] for i in mine['waiting'] if i['kind']=='skill'],[got['review']])
  self.assertFalse([i for i in store.approvals_mine(self.s)['waiting'] if i['kind'] in ('skill','memory')])   # a member decides none
  self.assertEqual(store.review_diff_mine(self.m,got['review'])['added'],['SKILL.md'])
  with self.assertRaises((Forbidden,ValueError)): store.review_diff_mine(self.s,got['review'])
  store.approval_rule_set('memories','all'); own=store.memory_save('',n,'mia proposes',hub_wide=True,author=self.m)
  self.assertNotIn(own['review'],[i['id'] for i in store.approvals_mine(self.m)['waiting']])   # never her own
  with self.assertRaisesRegex(ValueError,'not yours to decide'): store.approval_decide_mine(self.m,own['review'],'approve')
  done=store.approval_decide_mine(self.m,got['review'],'approve')
  self.assertEqual(done['version'],1); self.assertEqual(author(n),self.s)
  [d]=[d for d in store.approvals_inbox()['decided'] if d['item']==got['review']]; self.assertEqual(d['decided_by'],self.mia['name']+' (maintainer)')
  with self.assertRaisesRegex(ValueError,'No such request'): store.approval_decide_mine(self.m,got['review'],'approve')
 def test_the_alert_also_reaches_maintainers_who_decide(self):
  store.approval_rule_set('approvals_by','maintainers'); sent=[]
  with unittest.mock.patch.object(rv,'notify_wanted',return_value=True),unittest.mock.patch.object(rv,'notify_wanted_people',return_value=True),\
       unittest.mock.patch.object(rv,'notify_event',side_effect=lambda *a,**kw:sent.append(kw)):
   store.skill_publish('rev-ppl-'+self.t,skill('rev-ppl-'+self.t),'',self.s)
  self.assertIn(self.mia['id'],sent[0]['people']); self.assertNotIn(self.sam['id'],sent[0]['people'])

class ContentReviewSSOTests(SSOBase):
 """A hub maintainer signed in with team sign-in sees the diff and decides on their own page."""
 def tearDown(self):
  clean(); super().tearDown()
 def test_a_maintainer_reviews_on_their_own_page(self):
  token=self.session('rev-'+self.t,['hub-maint']); name=self.me(token,'me_info').json()['name']
  writer=store.tokens_create('Writer '+self.t,store.person_add('Writer '+self.t,'member')['id']); n='rev-sso-'+self.t
  got=store.skill_publish(n,skill(n),'from a member',writer['id']); self.assertTrue(got['waiting'])
  store.approval_rule_set('approvals_by','maintainers')
  mine=self.me(token,'me_approvals').json(); self.assertIn(got['review'],[i['id'] for i in mine['waiting']])
  d=self.me(token,'me_review_diff',id=got['review']); self.assertEqual(d.status_code,200,d.text); self.assertEqual(d.json()['added'],['SKILL.md'])
  self.assertIn('No such request',self.me(token,'me_review_diff',id='skill:nope').json()['error'])
  r=self.me(token,'me_approval_decide',id=got['review'],decision='approve'); self.assertEqual(r.status_code,200,r.text)
  self.assertEqual(author(n),writer['id'])
  [d]=[d for d in store.approvals_inbox()['decided'] if d['item']==got['review']]; self.assertEqual(d['decided_by'],name+' (maintainer)')
