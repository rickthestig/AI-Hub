"""Hub 1.60.1: fixes from the review of the Dec 4 changes. A file uploaded in parts is finished one part per short transaction
(hubstore/parts.py), so a big file never holds the database's write lock for long; deleting a project keeps past usage totals and the copies an
open legal hold kept (hubstore/revisions.py), and deleting a project's or a person's data keeps the copies another open hold covers
(hubstore/data_rules.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import parts as _parts
from hub_tests import retention_cases as rc
__all__=['BigFinishTests','ProjectDeleteKeepsHeldDataTests']

def upload(data,size=1000,device=None,skip=()):
 h=sha(data); pieces=[data[i:i+size] for i in range(0,len(data),size)]
 for seq,piece in enumerate(pieces):
  if seq not in skip: store.blob_part_put(h,seq,len(pieces),piece,device)
 return h
def count(sql,*args):
 with store.connect() as c: return c.execute(sql,args).fetchone()[0]

class BigFinishTests(unittest.TestCase):
 def before_each_move(self,fn):
  """Run fn before blob_finish moves each part (it checks the free disk space first, outside any transaction)."""
  real=_parts.shutil.disk_usage
  def check(path): fn(); return real(path)
  return unittest.mock.patch.object(_parts.shutil,'disk_usage',check)
 def stop_after(self,moves):
  """blob_finish stops, as on a full disk, once it has moved this many parts."""
  real=_parts.shutil.disk_usage; seen=[0]
  def check(path):
   seen[0]+=1; u=real(path)
   return u if seen[0]<=moves else u._replace(free=0)
  return unittest.mock.patch.object(_parts.shutil,'disk_usage',check)
 def left(self,h):
  return (count('SELECT count(*) FROM big_finishing WHERE hash=?',h),count('SELECT count(*) FROM big_uploads WHERE hash=?',h),
   count('SELECT count(*) FROM big_upload_parts WHERE hash=?',h))
 def test_parts_move_one_at_a_time_and_other_writers_get_in_between(self):
  data=os.urandom(5000); h=upload(data); waiting=[]
  def other_writer():
   waiting.append(count('SELECT count(*) FROM big_upload_parts WHERE hash=?',h))
   if store.PG:   # another pooled connection; it would wait and then fail with "database is locked" if the finish held the write lock
    with store.connect() as c: c.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)',('finish-test-'+h[:8],str(len(waiting))))
    return
   c=sqlite3.connect(store.DB,timeout=0.2)   # would fail with "database is locked" if the finish held the write lock
   try:
    c.execute('BEGIN IMMEDIATE'); c.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)',('finish-test-'+h[:8],str(len(waiting)))); c.commit()
   finally: c.close()
  with self.before_each_move(other_writer): self.assertEqual(store.blob_finish(None,h),{'hash':h,'size':5000,'complete':True})
  self.assertEqual(waiting,[5,4,3,2,1])
  self.assertEqual(b''.join(store.iter_blob(h,chunk=700)),data); self.assertEqual(self.left(h),(0,0,0))
  self.assertEqual(store.blob_parts(h),{'complete':True,'parts':0,'have':[]})
 def test_a_stopped_finish_continues_from_the_parts_it_moved(self):
  data=os.urandom(4000); h=upload(data)
  with self.stop_after(2), self.assertRaisesRegex(ValueError,'Low disk space'): store.blob_finish(None,h)
  self.assertIsNone(store.blob_size(h)); self.assertEqual(count('SELECT count(*) FROM big_parts WHERE hash=?',h),2)
  self.assertEqual(store.blob_parts(h),{'complete':False,'parts':4,'have':[0,1,2,3]})   # moved parts count as there
  self.assertGreater(store.hub_status()['upload_bytes'],3999)   # still an unfinished upload, counted once
  self.assertEqual(store.blob_finish(None,h)['size'],4000)
  self.assertEqual(b''.join(store.iter_blob(h,chunk=999)),data); self.assertEqual(self.left(h),(0,0,0))
 def test_a_part_sent_during_a_finish_stops_it_and_the_retry_uses_the_new_part(self):
  data=os.urandom(3000); h=upload(data)
  with self.stop_after(1), self.assertRaises(ValueError): store.blob_finish(None,h)
  store.blob_part_put(h,0,3,data[:1000])   # sent again although already moved: the upload's copy is used
  sent=[]
  def resend():
   if not sent: sent.append(1); store.blob_part_put(h,2,3,data[2000:])
  with self.before_each_move(resend), self.assertRaisesRegex(ValueError,'Upload changed while finishing'): store.blob_finish(None,h)
  self.assertIsNone(store.blob_size(h))
  self.assertEqual(store.blob_finish(None,h)['size'],3000); self.assertEqual(b''.join(store.iter_blob(h)),data)
 def test_a_wrong_file_after_a_stopped_finish_is_discarded_with_its_moved_parts(self):
  data=os.urandom(4000); h=upload(data)
  with self.stop_after(2), self.assertRaises(ValueError): store.blob_finish(None,h)
  store.blob_part_put(h,3,4,b'x'*1000)
  with self.assertRaisesRegex(ValueError,'does not match'): store.blob_finish(None,h)
  self.assertEqual(store.blob_parts(h),{'complete':False,'parts':0,'have':[]})
  self.assertEqual((count('SELECT count(*) FROM big_parts WHERE hash=?',h),count('SELECT count(*) FROM big_blobs WHERE hash=?',h)),(0,0)); self.assertEqual(self.left(h),(0,0,0))
 def test_another_devices_finish_waits_until_the_first_is_abandoned(self):
  data=os.urandom(3000); a,b='finish-a-'+tag(),'finish-b-'+tag(); h=upload(data,device=a); upload(data,device=b)
  with self.stop_after(1), self.assertRaises(ValueError): store.blob_finish(a,h)
  with self.assertRaisesRegex(ValueError,'being finished'): store.blob_finish(b,h)
  self.assertEqual(store.blob_parts(h,b),{'complete':False,'parts':3,'have':[0,1,2]})   # the other device's moved part is not its own
  with store.connect() as c: c.execute('UPDATE big_finishing SET beat=beat-? WHERE hash=?',(_parts.FINISH_STALE+60,h))
  self.assertEqual(store.blob_finish(b,h)['size'],3000); self.assertEqual(b''.join(store.iter_blob(h)),data)
  self.assertEqual(store.blob_finish(a,h),{'hash':h,'complete':True})
 def test_a_part_size_change_after_a_stopped_finish_starts_over(self):
  data=os.urandom(3000); h=upload(data)
  with self.stop_after(1), self.assertRaises(ValueError): store.blob_finish(None,h)
  store.blob_part_put(h,0,2,data[:1500])
  self.assertEqual(store.blob_parts(h),{'complete':False,'parts':2,'have':[0]})   # the parts moved for 3 pieces do not count
  store.blob_part_put(h,1,2,data[1500:])
  self.assertEqual(store.blob_finish(None,h)['size'],3000); self.assertEqual(b''.join(store.iter_blob(h)),data)
  self.assertEqual(count('SELECT count(*) FROM big_parts WHERE hash=?',h),2)

class ProjectDeleteKeepsHeldDataTests(rc.Base):
 def person(self,name):
  store.hub_mode_set('multi')
  u=store.person_add(name+' '+self.t,'member')['id']; store.project_member_set(self.p,u,'member')
  return u,store.tokens_create(name+' laptop '+self.t,u)['id']
 def test_a_project_delete_keeps_usage_totals(self):
  store.usage_tokens_report(self.k,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  store.project_delete(self.p,self.p)
  self.assertIsNone(rc.row('projects','id=?',(self.p,))); self.assertIsNotNone(rc.row('usage_tokens','project=?',(self.p,)))
 def test_a_project_delete_keeps_what_a_persons_hold_copied(self):
  u,key=self.person('Gus')
  store.agent_status_report(key,'claude','working','g1'+self.t,self.p,'f','Their work')
  store.usage_tokens_report(key,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  self.hold(u,'person'); store.project_delete(self.p,self.p)
  self.assertIsNone(rc.row('agent_status','project=?',(self.p,)))
  self.assertEqual([cp['row']['task'] for cp in rc.copies(user=u,tbl='agent_status')],['Their work'])   # copied before it went, and kept
  self.assertIsNotNone(rc.row('usage_tokens','project=? AND user=?',(self.p,u)))
 def test_a_project_data_delete_keeps_copies_a_persons_open_hold_covers(self):
  u,key=self.person('Hal')
  store.agent_status_report(key,'claude','working','h1'+self.t,self.p,'f','Held work')
  store.usage_tokens_report(key,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  self.hold(u,'person'); self.assertEqual(store.project_data_delete(self.p,confirm='Data '+self.t)['state'],'deleted')
  self.assertIsNone(rc.row('usage_tokens','project=?',(self.p,)))
  self.assertEqual({cp['tbl'] for cp in rc.copies(user=u,project=self.p)},{'agent_status','usage_tokens'})
 def test_a_person_data_delete_keeps_copies_a_projects_open_hold_covers(self):
  u,key=self.person('Ida')
  store.usage_tokens_report(key,[dict(input=10,output=1,model='claude-sonnet-4-6',project_id=self.p)])
  self.hold(); store.person_offboard(u,confirm=True)
  self.assertEqual(store.person_data_delete(u,confirm='Ida '+self.t)['state'],'deleted')
  self.assertIsNone(rc.row('usage_tokens','user=?',(u,)))
  self.assertEqual([cp['tbl'] for cp in rc.copies(project=self.p,user=u)],['usage_tokens'])
