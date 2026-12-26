"""The clash screen (hub 1.96.0, hubstore/clashes.py, docs/clashes.md): a merged save refused on clashing lines is kept, a person picks what to
keep from both sides, and it lands under the saver's name."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

import store
from hubstore import access, admins, approvals, clashes
from hubstore.save_hooks import Refused
from hubstore.textpatch import join_regions, merge3, merge_regions
from hubweb import operations

def rev(p): return store.get_project(p,history=False)['revision']
def text(p,path): return store.read_file(p,path,include_base64=False)['text']
class MergeRegionTests(unittest.TestCase):
 def test_regions_split_and_join(self):
  base='a\nb\nc\nd\ne\n'; ours='a\nB1\nc\nd\nE\n'; theirs='a\nB2\nc\nD\ne\n'
  segs=merge_regions(base,ours,theirs)
  clash=[s for s in segs if 'clash' in s]
  self.assertEqual(len(clash),1); self.assertEqual((clash[0]['clash'],clash[0]['base'],clash[0]['ours'],clash[0]['theirs']),([2,2],'b\n','B1\n','B2\n'))
  self.assertEqual(join_regions([s.get('same',s.get('ours')) for s in segs]),'a\nB1\nc\nD\nE\n')   # the one-side changes are kept either way
  self.assertEqual(join_regions([s.get('same',s.get('theirs')) for s in segs]),'a\nB2\nc\nD\nE\n')
 def test_a_clean_merge_has_no_regions_and_matches_merge3(self):
  import random
  rnd=random.Random(7)
  def mut(lines):
   l=list(lines)
   for _ in range(rnd.randint(0,3)):
    i=rnd.randint(0,len(l)); op=rnd.random()
    if op<.4 and l: l[min(i,len(l)-1)]=rnd.choice('XYZ')+'\n'
    elif op<.7: l.insert(i,rnd.choice('PQR')+'\n')
    elif l: del l[min(i,len(l)-1)]
   return l
  for _ in range(400):
   b=[rnd.choice('abcde')+'\n' for _ in range(rnd.randint(0,10))]; o,t=mut(b),mut(b)
   B,O,T=''.join(b),''.join(o),''.join(t); merged,conf=merge3(B,O,T); segs=merge_regions(B,O,T)
   has=any('clash' in s for s in segs)
   self.assertEqual(has,merged is None,(B,O,T))
   if merged is not None and B not in (O,T) and O!=T: self.assertEqual(join_regions([s['same'] for s in segs]),merged)
 def test_last_line_without_a_break(self):
  segs=merge_regions('x\n','x\nours','x\ntheirs')
  self.assertEqual(join_regions([segs[0]['same'],segs[1]['ours'],segs[1]['theirs']]),'x\nours\ntheirs')

class ClashTests(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.k=store.tokens_create('Clash key '+self.t)['id']; self.other=store.tokens_create('Other clash key '+self.t)['id']
  self.p=store.create_project('Clash '+self.t)['id']
  save(self.p,{'a.txt':'one\ntwo\nthree\nfour\nfive\n','b.txt':'bee\n','img.bin':b'\x00\x01'})
  self.base=rev(self.p)
  store.patch_files(self.p,self.base,'theirs',[{'path':'a.txt','old':'two','new':'TWO by other'},{'path':'b.txt','content':'b other\n'}],auth=self.other,session='o-1')
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c: c.execute("UPDATE clashes SET state='dropped' WHERE project=?",(self.p,))
 def clash(self,**kw):
  with self.assertRaises(Refused) as got:
   store.patch_files(self.p,self.base,'mine',[{'path':'a.txt','old':'two\nthree','new':'two mine\nthree'},{'path':'a.txt','old':'five','new':'FIVE'},
                                           {'path':'c.txt','content':'new file\n'}],merge=True,auth=self.k,session='m-1',**kw)
  return got.exception
 def test_a_clashing_merge_is_refused_kept_and_lands_after_picks(self):
  before=rev(self.p); e=self.clash()
  self.assertIn('nothing saved',str(e)); self.assertIn('kept as clash:',str(e)); cid=e.details['clash']
  self.assertEqual(rev(self.p),before)   # still all or nothing
  self.assertEqual(self.clash().details['clash'],cid)   # a retry keeps no second copy
  item=next(i for i in store.approvals_inbox()['waiting'] if i['id']==cid)
  self.assertEqual((item['kind'],item['asked_by'],item['files']),('clash','Clash key '+self.t,2))
  v=store.clash_get(cid)
  files={f['path']:f for f in v['files']}
  self.assertEqual((files['a.txt']['status'],files['c.txt']['status'],v['open'],v['ready']),('clash','clean',1,False))
  reg=files['a.txt']['regions'][0]
  self.assertEqual((reg['base'],reg['project'],reg['incoming']),('two\n','TWO by other\n','two mine\n'))
  with self.assertRaisesRegex(ValueError,'Pick what to keep first'): store.approval_approve(cid)
  with self.assertRaisesRegex(ValueError,'needs no pick'): store.clash_pick(cid,'c.txt','incoming')
  with self.assertRaisesRegex(ValueError,'one region at a time'): store.clash_pick(cid,'a.txt','text',text='x')
  v=store.clash_pick(cid,'a.txt','both',region=0); self.assertTrue(v['ready'])
  self.assertIn('+two mine',store.review_diff(cid)['files'][0]['diff'])
  done=store.approval_approve(cid)
  self.assertEqual(done['revision'],before+1)
  self.assertEqual(text(self.p,'a.txt'),'one\nTWO by other\ntwo mine\nthree\nfour\nFIVE\n')   # the other side's change and both of mine
  self.assertEqual(text(self.p,'c.txt'),'new file\n'); self.assertEqual(text(self.p,'b.txt'),'b other\n')
  self.assertIn('Clash key '+self.t,json.dumps(store.file_history(self.p,'a.txt')))   # under the key that made the clash
  mine=store.clashes_mine(self.p,auth=self.k)['clashes'][0]
  self.assertEqual((mine['state'],mine['revision'],mine['decided_by']),('landed',before+1,'You (portal)'))
  self.assertEqual(store.approvals_inbox()['decided'][0]['item'],cid)
 def test_own_text_and_picks_reset_when_the_project_moves(self):
  cid=self.clash().details['clash']
  store.clash_pick(cid,'a.txt','text',region=0,text='settled\n')
  self.assertTrue(store.clash_get(cid)['ready'])
  store.patch_files(self.p,rev(self.p),'again',[{'path':'a.txt','old':'TWO by other','new':'TWO by other, again'}],auth=self.other,session='o-1')
  v=store.clash_get(cid); f=next(x for x in v['files'] if x['path']=='a.txt')
  self.assertTrue(f.get('picks_dropped')); self.assertFalse(v['ready'])
  store.clash_pick(cid,'a.txt','text',region=0,text='settled\n'); store.approval_approve(cid)
  self.assertEqual(text(self.p,'a.txt'),'one\nsettled\nthree\nfour\nFIVE\n')
 def test_redoing_it_drops_the_kept_clash_and_decline_drops(self):
  cid=self.clash().details['clash']
  store.patch_files(self.p,rev(self.p),'redo',[{'path':'a.txt','old':'five','new':'FIVE'},{'path':'c.txt','content':'new file, again\n'}],auth=self.k,session='m-1')
  self.assertEqual(store.clashes_mine(auth=self.k)['clashes'][0]['state'],'replaced')
  self.assertNotIn(cid,[i['id'] for i in store.approvals_inbox()['waiting']])
  cid=self.clash().details['clash']
  store.approval_decline(cid)
  self.assertEqual(store.clashes_mine(auth=self.k)['clashes'][0]['state'],'dropped')
  cid=self.clash().details['clash']; store.clash_withdraw(cid,auth=self.k)
  with self.assertRaisesRegex(ValueError,'No such clash of yours'): store.clash_withdraw(cid,auth=self.other)
 def test_off_portal_and_binary_files(self):
  store.teamwork_settings_set({'clashes':'off'}); self.addCleanup(store.teamwork_settings_set,{'clashes':None})
  e=self.clash(); self.assertNotIn('clash',e.details); self.assertNotIn('kept',str(e))
  store.teamwork_settings_set({'clashes':None})
  with self.assertRaises(Refused) as got:   # the portal is never kept
   store.patch_files(self.p,self.base,'portal',[{'path':'a.txt','old':'two','new':'2'}],merge=True,auth='web')
  self.assertNotIn('clash',got.exception.details)
  store.checkpoint(self.p,rev(self.p),'bin other',files={'img.bin':enc(b'\x00\x02')},auth=self.other)
  with self.assertRaises(Refused) as got:
   store.checkpoint(self.p,self.base,'bin mine',files={'img.bin':enc(b'\x00\x03')},merge=True,auth=self.k)
  cid=got.exception.details['clash']; f=store.clash_get(cid)['files'][0]
  self.assertEqual((f['path'],f['status'],f['project_side'],f['incoming_side']),('img.bin','whole','binary','binary'))
  with self.assertRaisesRegex(ValueError,'whole'): store.clash_pick(cid,'img.bin','both')
  store.clash_pick(cid,'img.bin','incoming'); store.approval_approve(cid)
  self.assertEqual(base64.b64decode(store.read_file(self.p,'img.bin')['content_base64']),b'\x00\x03')
 def test_an_approved_change_that_no_longer_applies_waits_as_a_clash(self):
  got=store.propose_change(self.p,rev(self.p),'Fix two',[{'path':'a.txt','old':'TWO by other','new':'two fixed'}],auth=self.k)
  store.patch_files(self.p,rev(self.p),'theirs again',[{'path':'a.txt','old':'TWO by other','new':'TWO again'}],auth=self.other,session='o-1')
  with self.assertRaisesRegex(Refused,'clash screen now as clash:') as e: store.approval_approve(got['id'])
  cid=e.exception.details['clash']
  self.assertEqual(store.proposals_mine(auth=self.k)['proposals'][0]['state'],'clash')
  self.assertNotIn(got['id'],[i['id'] for i in store.approvals_inbox()['waiting']])
  store.clash_pick(cid,'a.txt','incoming'); done=store.approval_approve(cid)
  self.assertEqual(text(self.p,'a.txt'),'one\ntwo fixed\nthree\nfour\nfive\n')
  self.assertNotIn(cid,[i['id'] for i in store.approvals_inbox()['waiting']])
  p=store.proposals_mine(auth=self.k)['proposals'][0]; self.assertEqual((p['state'],p['revision']),('approved',done['revision']))
 def test_settings_and_who_may_call(self):
  s=store.teamwork_settings()['settings']; self.assertEqual((s['clashes'],s['clash_days']),('keep',14))
  with self.assertRaises(ValueError): store.teamwork_settings_set({'clash_days':5})
  for op in ('clashes_list','clash_get','clash_pick'): self.assertIn(op,operations.ADMIN)
  for op in ('clashes_mine','clash_withdraw'): self.assertIn(op,operations.OPS)
  self.assertIn('clashes_mine',access.READ_OPS); self.assertIn('clash_withdraw',access.WRITES)
 def test_a_project_maintainer_settles_it_from_their_own_page(self):
  store.hub_mode_set('multi'); self.addCleanup(store.hub_mode_set,'single',confirm=True)
  mia=store.person_add('Mia clash '+self.t,'maintainer'); store.project_member_set(self.p,mia['id'],'maintainer')
  sam=store.person_add('Sam clash '+self.t,'member'); store.project_member_set(self.p,sam['id'],'member')
  mk=store.tokens_create('mia laptop '+self.t,mia['id'])['id']; sk=store.tokens_create('sam laptop '+self.t,sam['id'])['id']
  cid=self.clash().details['clash']
  self.assertFalse(store.approvals_mine(mk)['allowed'])   # the owner decides alone until approvals_by is maintainers
  store.teamwork_settings_set({'approvals_by':'maintainers'}); self.addCleanup(store.teamwork_settings_set,{'approvals_by':None})
  self.assertIn(cid,[i['id'] for i in store.approvals_mine(mk)['waiting'] if i['kind']=='clash'])
  self.assertFalse([i for i in store.approvals_mine(sk)['waiting'] if i['kind']=='clash'])   # a member settles none
  with self.assertRaises((ValueError,store.Forbidden)): store.clash_get_mine(sk,cid)
  self.assertFalse(store.clash_get_mine(mk,cid)['ready'])
  self.assertTrue(store.clash_pick_mine(mk,cid,'a.txt','incoming')['ready'])
  done=store.approval_decide_mine(mk,cid,'approve')
  self.assertEqual(rev(self.p),done['revision']); self.assertEqual(text(self.p,'a.txt'),'one\ntwo mine\nthree\nfour\nFIVE\n')   # incoming is the kept save's side
  self.assertIn('(maintainer)',store.clash_get(cid)['decided_by'])
 def test_the_pages(self):
  html=(ROOT/'static'/'clashes.html').read_text(encoding='utf-8'); js=(ROOT/'static'/'clashes.js').read_text(encoding='utf-8')
  self.assertIn('<script src="clashes.js" defer></script>',html); self.assertEqual(html.count('<script'),5)   # theme-boot, how long nobody did anything (js/idle-use.js, hub 1.282.0), signing in again in place (js/reauth.js, hub 1.231.0), the shared questions (js/ask.js, hub 1.211.0) and its own, no inline code
  self.assertNotIn('innerHTML',js); self.assertNotIn('eval(',js)
  for op in ('clashes_list','clash_get','clash_pick','approval_approve','approval_decline','me_approvals','me_clash_get','me_clash_pick','me_approval_decide'): self.assertIn(f"'{op}'",js)
  page=(ROOT/'static'/'js'/'settings-page.js').read_text(encoding='utf-8')
  self.assertIn("'settings-teamwork-clashes'",page); self.assertIn('TEAMWORK_CLASH_KEYS',page); self.assertIn("'static/clashes.html'",page)
  self.assertIn("clash:['Clash'",(ROOT/'static'/'js'/'approvals.js').read_text(encoding='utf-8'))
  self.assertIn("static/clashes.html?me=1#",(ROOT/'static'/'js'/'me.js').read_text(encoding='utf-8'))
 @unittest.skipUnless(__import__('shutil').which('node'),'node is not installed')
 def test_the_page_script_with_real_answers(self):
  import subprocess, tempfile
  cid=self.clash().details['clash']; got=store.clash_get(cid)
  [f]=[f for f in got['files'] if f['status']=='clash']
  answers=dict(list=store.clashes_list(self.p,'open'),clash=got,picked=store.clash_pick(cid,f['path'],'incoming',f['regions'][0]['region']))
  with tempfile.NamedTemporaryFile('w',suffix='.json',delete=False) as t: json.dump(answers,t)
  self.addCleanup(os.unlink,t.name)
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'clashes_page_test.js'),str(ROOT/'static'/'clashes.js'),t.name],capture_output=True,text=True,timeout=60)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('clash page ok',r.stdout)
