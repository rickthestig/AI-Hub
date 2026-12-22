"""Client sync: three-way merges and conflicts."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)

class SyncMergeTests:
 def write(self,root,name,text): (root/name).parent.mkdir(parents=True,exist_ok=True); (root/name).write_bytes(text.encode())
 def start(self,files):
  for n,t in files.items(): self.write(self.a,n,t)
  client.push(self.a,'base'); client.pull(self.b)
 def test_merge3_combines_separate_edits_and_refuses_overlapping_ones(self):
  base='one\ntwo\nthree\nfour\nfive\n'
  self.assertEqual(client.merge3(base,'ONE\ntwo\nthree\nfour\nfive\n','one\ntwo\nthree\nfour\nFIVE\nsix\n'),('ONE\ntwo\nthree\nfour\nFIVE\nsix\n',True))
  self.assertEqual(client.merge3(base,'one\ntwo\nX\nfour\nfive\n','one\ntwo\nX\nfour\nfive\n'),('one\ntwo\nX\nfour\nfive\n',True))  # the same edit twice
  self.assertEqual(client.merge3(base,base,'one\nfive\n'),('one\nfive\n',True)); self.assertEqual(client.merge3(base,'one\nfive\n',base),('one\nfive\n',True))
  self.assertEqual(client.merge3(base,'one\ntwo\nA\nfour\nfive\n','one\ntwo\nB\nfour\nfive\n'),(None,False))
  self.assertEqual(client.merge3(base,'one\nnew\ntwo\nthree\nfour\nfive\n','one\nother\ntwo\nthree\nfour\nfive\n'),(None,False))  # inserted at the same place
  self.assertEqual(client.merge3(base,'one\nthree\nfour\nfive\n','one\nTWO\nthree\nfour\nfive\n'),(None,False))  # deleted here, changed there
  self.assertEqual(client.merge3('a\r\nb\r\n','A\r\nb\r\n','a\r\nb\r\nc\r\n'),('A\r\nb\r\nc\r\n',True))  # line endings are kept
 def test_push_merges_newer_hub_work_into_local_edits(self):
  self.start({'code.py':'a=1\nb=2\nc=3\nd=4\n','keep.txt':'same','gone.txt':'old','theirs.txt':'v1'})
  self.write(self.a,'code.py','a=1\nb=2\nc=3\nd=40\n'); self.write(self.a,'theirs.txt','v2'); (self.a/'gone.txt').unlink(); self.write(self.a,'added.txt','from a'); client.push(self.a,'from a')
  self.write(self.b,'code.py','a=10\nb=2\nc=3\nd=4\n'); self.write(self.b,'mine.txt','from b')
  with self.assertRaisesRegex(RuntimeError,'Local edits would be overwritten'): client.pull(self.b)
  with self.assertRaisesRegex(RuntimeError,'Conflict'): client.push(self.b,'plain push still refuses')
  self.assertFalse((self.b/'.aihub'/'pending.json').exists())   # refused as a whole, so dropped (client aihub-1.25.0); the files are still here
  client.push_merging(self.b,'from b')
  self.assertEqual((self.b/'code.py').read_text(),'a=10\nb=2\nc=3\nd=40\n'); self.assertEqual((self.b/'theirs.txt').read_text(),'v2'); self.assertFalse((self.b/'gone.txt').exists()); self.assertEqual((self.b/'added.txt').read_text(),'from a')
  got=store.get_project(self.project); self.assertEqual((got['revision'],got['checkpoint']['summary']),(3,'from b'))
  self.assertEqual(base64.b64decode(store.read_file(self.project,'code.py')['content_base64']).decode(),'a=10\nb=2\nc=3\nd=40\n'); self.assertEqual(set(got['manifest']),{'code.py','keep.txt','theirs.txt','added.txt','mine.txt'})
  client.pull(self.a); self.assertEqual((self.a/'mine.txt').read_text(),'from b')
 def test_a_real_conflict_waits_and_everything_else_is_combined(self):
  self.start({'code.py':'a=1\nb=2\n','bin.dat':'x','del.txt':'d','other.txt':'o'})
  self.write(self.a,'code.py','a=5\nb=2\n'); (self.a/'bin.dat').write_bytes(b'\xff\xfe\x00A'); self.write(self.a,'del.txt','changed'); self.write(self.a,'other.txt','o2'); self.write(self.a,'both.txt','a'); client.push(self.a,'from a')
  self.write(self.b,'code.py','a=6\nb=2\n'); (self.b/'bin.dat').write_bytes(b'\xff\xfe\x00B'); (self.b/'del.txt').unlink(); self.write(self.b,'both.txt','b')
  before={p.relative_to(self.b).as_posix():p.read_bytes() for p in self.b.rglob('*') if p.is_file() and '.aihub' not in p.parts}
  with self.assertRaises(RuntimeError) as failed: client.sync(self.b)
  text=str(failed.exception)
  for name in ('code.py (both sides changed the same lines)','bin.dat (not mergeable text','del.txt (deleted on one side','both.txt (added on both sides)'): self.assertIn(name,text)
  self.assertNotIn('other.txt',text)
  # the file only the hub changed arrived (before the conflicts waited one by one, sync changed nothing at all); every file in conflict is as it was here
  self.assertEqual({p.relative_to(self.b).as_posix():p.read_bytes() for p in self.b.rglob('*') if p.is_file() and '.aihub' not in p.parts},{**before,'other.txt':b'o2'})
  self.assertEqual(client.load(self.b/'.aihub'/'state.json')['revision'],2); self.assertFalse((self.b/'.aihub'/'staging').exists()); self.assertFalse((self.b/'.aihub'/'sync.lock').exists())
  with self.assertRaisesRegex(RuntimeError,'Cannot combine 4 files'): client.push_merging(self.b,'cannot')
  self.assertFalse((self.b/'.aihub'/'pending.json').exists()); self.assertEqual(store.get_project(self.project)['revision'],2)
 def test_sync_without_local_edits_is_a_pull_and_is_idempotent(self):
  self.start({'x.txt':'1'}); self.write(self.a,'x.txt','2'); client.push(self.a,'two')
  client.sync(self.b); self.assertEqual((self.b/'x.txt').read_text(),'2'); client.sync(self.b)
  self.assertEqual(client.load(self.b/'.aihub'/'state.json')['revision'],2); client.push(self.b,'nothing')
  self.assertEqual(store.get_project(self.project)['revision'],2)
