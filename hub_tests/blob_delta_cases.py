"""Changed parts only (hub 1.39.0, client aihub-1.20.0): block fingerprints of a stored file, a file built from a stored one and a delta, byte
ranges of a stored file (hubstore/blob_delta.py, hubweb/uploads.py), and the client sending and fetching only the changed parts
(client/aihubclient/delta.py). DeltaSyncTests run on EndToEnd's live server (test_hub.py copies them there)."""
from hub_tests.fixtures import *  # noqa: F401,F403
import struct, zlib
from unittest.mock import patch
from hubstore import blob_delta


def delta(*ops):
 """A delta body: ('C', offset, length) copies from the base, bytes are new content."""
 out=bytearray(b'AIHD1')
 for op in ops:
  if isinstance(op,(bytes,bytearray)): out+=b'L'+struct.pack('>Q',len(op))+op
  else: out+=b'C'+struct.pack('>QQ',op[1],op[2])
 return bytes(out+b'E')


def stored(data):
 h=sha(data); store.put_blob(h,data); return h


def in_parts(data,size):
 h=sha(data); pieces=[data[i:i+size] for i in range(0,len(data),size)]
 for seq,piece in enumerate(pieces): store.blob_part_put(h,seq,len(pieces),piece)
 store.blob_finish(None,h); return h


class BlobDeltaStoreTests(unittest.TestCase):
 def test_signature_fingerprints_every_block(self):
  data=os.urandom(100_000+123); h=stored(data); sig=store.blob_signature(None,h)
  self.assertEqual((sig['hash'],sig['size'],sig['block']),(h,len(data),2048))
  self.assertEqual(sig['count'],-(-len(data)//2048))
  weak=struct.unpack(f">{sig['count']}I",base64.b64decode(sig['weak'])); strong=base64.b64decode(sig['strong'])
  for i in range(sig['count']):
   block=data[i*2048:(i+1)*2048]
   self.assertEqual(weak[i],zlib.adler32(block),i); self.assertEqual(strong[i*8:i*8+8],hashlib.blake2b(block,digest_size=8).digest(),i)
  self.assertEqual(store.blob_signature(None,h,block=8192)['count'],-(-len(data)//8192))   # a block size the client asks for
  for bad in (1000,3000,2*1024*1024,True,'x'):
   with self.assertRaises(ValueError): store.blob_signature(None,h,block=bad)
  with self.assertRaisesRegex(ValueError,'Blob not found'): store.blob_signature(None,sha(b'nothing stored'))

 def test_block_size_grows_with_the_file(self):
  self.assertEqual(blob_delta.block_size(0),2048); self.assertEqual(blob_delta.block_size(4*1024*1024),2048)
  self.assertEqual(blob_delta.block_size(20*1024*1024),8192); self.assertEqual(blob_delta.block_size(1<<34),1<<18)   # 16 GiB: at most 65536 blocks
  for size in (1,10**6,10**8,10**10): self.assertLessEqual(-(-size//blob_delta.block_size(size)),blob_delta.SIG_MAX_BLOCKS)

 def test_a_file_stored_in_parts_reads_and_signs_like_one_row(self):
  data=os.urandom(10_000); h=in_parts(data,3000)
  with blob_delta.BlobReader(h) as r:
   self.assertEqual(r.size,len(data))
   for start,length in ((0,10_000),(2999,2),(2500,4000),(9999,1),(6000,0)): self.assertEqual(b''.join(r.read(start,length,chunk=700)),data[start:start+length])
   with self.assertRaises(ValueError): list(r.read(9000,2000))
  self.assertEqual(store.blob_signature(None,h),store.blob_signature(None,stored(data)))

 def test_a_delta_builds_the_new_file_and_checks_it(self):
  base=os.urandom(50_000); b=stored(base)
  new=base[:20_000]+b'changed in the middle'+base[20_100:]+b'and an end'
  body=delta(('C',0,20_000),b'changed in the middle',('C',20_100,29_900),b'and an end')
  r=store.blob_delta_put(sha(new),b,len(new),body)
  self.assertTrue(r['stored']); self.assertEqual(r['copied'],49_900); self.assertEqual(b''.join(store.iter_blob(sha(new))),new)
  self.assertFalse(store.blob_delta_put(sha(new),b,len(new),body)['stored'])   # already there
  other=base[:10]+b'x'
  with self.assertRaisesRegex(ValueError,'does not match its hash'): store.blob_delta_put(sha(b'something else'+other),b,len(other),delta(('C',0,10),b'x'))
  self.assertIsNone(store.blob_size(sha(b'something else'+other)))

 def test_a_bad_delta_is_refused_and_stores_nothing(self):
  base=os.urandom(5000); b=stored(base); new=base[:100]+b'!'; h=sha(new)
  cases={'Not a delta':b'XXXXX'+delta(('C',0,100),b'!')[5:],'past the end':delta(('C',4990,111)),'larger than its size':delta(('C',0,100),b'!!'),
         'another size':delta(('C',0,100)),'Bytes after the end':delta(('C',0,100),b'!')+b'z','without its end mark':delta(('C',0,100),b'!')[:-1],
         'cut short':delta(('C',0,100))[:12],'Unknown record':b'AIHD1Q'}
  for message,body in cases.items():
   with self.assertRaisesRegex(ValueError,message): store.blob_delta_put(h,b,len(new),body)
  for size in (-1,True,'5'):
   with self.assertRaisesRegex(ValueError,'Invalid size'): store.blob_delta_put(h,b,size,delta(('C',0,100),b'!'))
  with self.assertRaisesRegex(ValueError,'Limit: 0 MiB'): store.blob_delta_put(h,b,len(new),delta(('C',0,100),b'!'),limit=50)
  with self.assertRaisesRegex(ValueError,'Blob not found'): store.blob_delta_put(h,sha(b'no base'),len(new),delta(b'x'))
  self.assertIsNone(store.blob_size(h)); self.assertEqual([p for p in os.listdir(store.DATA) if p.startswith('delta-')],[])   # no spooled copy is left

 def test_a_restricted_key_builds_only_from_files_it_may_read(self):
  t=store.tokens_create('delta restricted '+tag()); store.device_restrict(t['id'])
  p=store.create_project('Delta '+tag())['id']; store.access_grant(p,t['id'])
  secret=os.urandom(4000); s=stored(secret)   # in no project of the key's
  new=secret[:3000]+b'mine'
  with self.assertRaisesRegex(ValueError,'Blob not found'): store.blob_delta_put(sha(new),s,len(new),delta(('C',0,3000),b'mine'),t['id'])
  with self.assertRaisesRegex(ValueError,'Blob not found'): store.blob_signature(t['id'],s)
  save(p,{'a.bin':secret})   # now in its project: readable
  self.assertEqual(store.blob_signature(t['id'],s)['size'],4000)
  self.assertTrue(store.blob_delta_put(sha(new),s,len(new),delta(('C',0,3000),b'mine'),t['id'])['stored'])
  self.assertEqual(store.allowed_hashes(t['id'],[sha(new)]),{sha(new)})   # staged by that key, so it may save it
  other=store.tokens_create('delta restricted 2 '+tag()); store.device_restrict(other['id']); store.access_grant(p,other['id'])
  self.assertFalse(store.allowed_hashes(other['id'],[sha(new)]))
  self.assertTrue(store.blob_delta_put(sha(new),s,len(new),delta(('C',0,3000),b'mine'),other['id'])['stored'])   # already stored: proven, then staged by it
  self.assertEqual(store.allowed_hashes(other['id'],[sha(new)]),{sha(new)})

 def test_a_large_result_is_stored_in_parts(self):
  base=os.urandom(30_000); b=in_parts(base,7000); new=base+os.urandom(9000)
  with patch('hubstore.blob_delta.MAX_BLOB',20_000), patch('hubstore.blob_delta.STORE_PART',8000):
   self.assertTrue(store.blob_delta_put(sha(new),b,len(new),delta(('C',0,30_000),new[30_000:]))['stored'])
  with store.connect() as c: self.assertEqual(c.execute('SELECT parts FROM big_blobs WHERE hash=?',(sha(new),)).fetchone()[0],5)
  self.assertEqual(b''.join(store.iter_blob(sha(new))),new)

 def test_ranges_are_checked_and_read_in_batches(self):
  data=os.urandom(20_000); h=in_parts(data,6000)
  pairs,total,size=store.check_ranges(h,[[0,10],[5999,2],[19_990,10]])
  self.assertEqual((pairs,total,size),([(0,10),(5999,2),(19_990,10)],22,20_000))
  self.assertEqual(store.read_ranges(h,pairs),data[:10]+data[5999:6001]+data[19_990:])
  for bad in ([],[[0,0]],[[-1,5]],[[19_995,10]],[[0]],[['0',5]],[[True,5]],'0-5',[[0,5]]*(store.RANGES_COUNT+1)):
   with self.assertRaises(ValueError): store.check_ranges(h,bad)
  with patch('hubstore.blob_delta.RANGES_MAX',100), self.assertRaisesRegex(ValueError,'smaller batches'): store.check_ranges(h,[[0,101]])
  with self.assertRaisesRegex(ValueError,'Blob not found'): store.check_ranges(sha(b'none'),[[0,1]])
  batches=list(store.range_batches([(0,7),(10,3),(20,9)],limit=5))
  self.assertEqual(batches,[[(0,5)],[(5,2),(10,3)],[(20,5)],[(25,4)]])
  self.assertEqual(b''.join(store.read_ranges(h,batch) for batch in store.range_batches(pairs,limit=7)),store.read_ranges(h,pairs))


class BlobDeltaHttpTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app); t=store.tokens_create('delta http '+tag()); cls.auth={'Authorization':'Bearer '+t['token']}
  ro=store.tokens_create('delta read-only '+tag())
  with store.connect() as c: c.execute('UPDATE tokens SET read_only=1 WHERE id=?',(ro['id'],))
  cls.read_only={'Authorization':'Bearer '+ro['token']}
 def rpc(self,headers,op,**args): return self.http.post('/api/rpc',json={'op':op,'args':args},headers=headers)
 def test_signature_over_rpc_for_client_keys_read_only_too(self):
  data=os.urandom(9000); h=stored(data)
  for headers in (self.auth,self.read_only):
   r=self.rpc(headers,'blob_signature',hash=h); self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['count'],5)
  self.assertEqual(self.rpc(self.auth,'blob_signature',hash=sha(b'gone')).json(),{'error':'Blob not found'})
  self.assertIn('Unknown operation',self.rpc({'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'},'blob_signature',hash=h).text)   # the portal is not a computer
 def test_put_with_a_base_stores_the_built_file(self):
  base=os.urandom(30_000); b=stored(base); new=b'start '+base[:29_000]; h=sha(new)
  body=delta(b'start ',('C',0,29_000))
  r=self.http.put(f'/api/blob/{h}?base={b}&size={len(new)}',content=body,headers=self.auth)
  self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.json()['copied'],29_000)
  self.assertEqual(self.http.get('/api/blob/'+h,headers=self.auth).content,new)
  self.assertEqual(self.http.put(f'/api/blob/{h}?base=nothex&size=5',content=body,headers=self.auth).status_code,400)
  self.assertEqual(self.http.put(f'/api/blob/{h}?base={b}&size=x',content=body,headers=self.auth).status_code,400)
  self.assertEqual(self.http.put(f'/api/blob/{sha(b"q")}?base={sha(b"no base")}&size=1',content=delta(b'q'),headers=self.auth).status_code,404)
  bad=self.http.put(f'/api/blob/{sha(b"zz"+base[:5])}?base={b}&size=7',content=delta(b'zz',('C',1,5)),headers=self.auth)
  self.assertEqual((bad.status_code,bad.json()['error']),(400,'Blob content does not match its hash'))   # the client's "File changed during push" wording
  with patch.object(store,'DELTA_MAX',10):
   self.assertEqual(self.http.put(f'/api/blob/{sha(b"q2")}?base={b}&size=2',content=delta(b'q2'),headers=self.auth).status_code,413)
  over=self.http.put(f'/api/blob/{sha(b"y"*10)}?base={b}&size={store.MAX_FILE+1}',content=delta(b'y'),headers=self.auth)
  self.assertEqual(over.status_code,413)
  self.assertEqual(self.http.put(f'/api/blob/{h}?base={b}&size={len(new)}',content=body,headers=self.read_only).status_code,403)
 def test_ranges_endpoint_answers_the_bytes_asked_for(self):
  data=os.urandom(12_000); h=in_parts(data,5000)
  r=self.http.post(f'/api/blob/{h}/ranges',json={'ranges':[[0,3],[4999,2],[11_000,1000]]},headers=self.auth)
  self.assertEqual(r.status_code,200,r.text); self.assertEqual(r.content,data[:3]+data[4999:5001]+data[11_000:]); self.assertEqual(r.headers['content-length'],'1005')
  self.assertEqual(self.http.post(f'/api/blob/{h}/ranges',json={'ranges':[[0,3]]},headers=self.read_only).content,data[:3])
  self.assertEqual(self.http.post(f'/api/blob/{h}/ranges',json={'ranges':[[11_999,2]]},headers=self.auth).status_code,400)
  self.assertEqual(self.http.post(f'/api/blob/{h}/ranges',content=b'not json',headers=self.auth).status_code,400)
  self.assertEqual(self.http.post(f'/api/blob/{h}/ranges',json=[1,2],headers=self.auth).status_code,400)
  self.assertEqual(self.http.post(f'/api/blob/{sha(b"none")}/ranges',json={'ranges':[[0,1]]},headers=self.auth).status_code,404)
  self.assertEqual(self.http.post('/api/blob/nothex/ranges',json={'ranges':[[0,1]]},headers=self.auth).status_code,400)
  big=self.http.post(f'/api/blob/{h}/ranges',json={'ranges':[[0,1]]*5000},headers=self.auth)   # many batches of one connection each
  self.assertEqual(big.content,data[:1]*5000)
 def test_a_restricted_key_reads_ranges_of_its_own_files_only(self):
  t=store.tokens_create('delta ranges restricted '+tag()); store.device_restrict(t['id']); headers={'Authorization':'Bearer '+t['token']}
  data=os.urandom(3000); h=stored(data)
  self.assertEqual(self.http.post(f'/api/blob/{h}/ranges',json={'ranges':[[0,10]]},headers=headers).status_code,404)
  p=store.create_project('Ranges '+tag())['id']; store.access_grant(p,t['id']); save(p,{'r.bin':data})
  self.assertEqual(self.http.post(f'/api/blob/{h}/ranges',json={'ranges':[[0,10]]},headers=headers).content,data[:10])


class DeltaMatchTests(unittest.TestCase):
 """The client's search, without a hub: the signature comes from the hub's own code."""
 def sig(self,data,block=0):
  h=stored(data); r=store.blob_signature(None,h,block)
  count=r['count']; strong=base64.b64decode(r['strong'])
  return {'size':r['size'],'block':r['block'],'count':count,'weak':list(struct.unpack(f'>{count}I',base64.b64decode(r['weak']))),'strong':[strong[i:i+8] for i in range(0,len(strong),8)]}
 def file(self,data):
  p=Path(tempfile.mkdtemp())/'f.bin'; p.write_bytes(data); return p
 def rebuild(self,base,body):
  out=bytearray()
  for op in blob_delta._ops(body): out+=base[op[1]:op[1]+op[2]] if op[0]=='C' else op[1]
  return bytes(out)
 def test_encode_finds_shifted_and_moved_blocks(self):
  base=os.urandom(600_000); s=self.sig(base)
  for new in (base[:1000]+b'inserted'+base[1000:],base[:300_000]+os.urandom(5000)+base[305_000:],base[200_000:]+base[:200_000],base+b'appended',
              b'prepended'+base,base[:-3000]):
   body,copied=client.delta_encode(self.file(new),s)
   self.assertEqual(self.rebuild(base,body),new); self.assertGreater(copied,len(new)-20_000); self.assertLess(len(body),25_000)
 def test_encode_declines_a_file_with_little_in_common(self):
  base=os.urandom(400_000); s=self.sig(base)
  self.assertIsNone(client.delta_encode(self.file(os.urandom(400_000)),s))
  self.assertIsNone(client.delta_encode(self.file(base[:50_000]+os.urandom(350_000)),s))   # most of it is new
  self.assertIsNone(client.delta_encode(self.file(b''),s))
 def test_locate_finds_the_new_files_blocks_in_the_old_one(self):
  new=os.urandom(500_000); s=self.sig(new)
  old=new[:100_000]+os.urandom(3000)+new[110_000:]   # 10 KB of the new file are missing here, the rest is shifted
  found=client.delta_locate(self.file(old),s); B=s['block']
  for i,at in enumerate(found):
   if at is not None: self.assertEqual(old[at:at+B],new[i*B:i*B+B],i)
  self.assertLessEqual(sum(1 for at in found if at is None),8)
  zeros=bytes(100_000)+b'tail'; z=self.sig(zeros)   # identical blocks are found together
  self.assertTrue(all(at is not None for at in client.delta_locate(self.file(bytes(50_000)+b'tail'),z)[:20]))
 def test_the_search_gives_up_on_unrelated_content(self):
  s=self.sig(os.urandom(300_000)); stats={'limit':10**9,'quiet':50_000}
  self.assertEqual(list(client.delta_matches(os.urandom(300_000),s,stats)),[]); self.assertEqual(stats['rolled'],50_000)


class DeltaSyncTests:
 """Copied onto EndToEnd (test_hub.py): the real client against the live hub."""
 def spy(self,name):
  calls=[]; real=getattr(client,name)
  def wrapped(*a,**k):
   r=real(*a,**k); calls.append(r); return r
  setattr(client,name,wrapped); self.addCleanup(setattr,client,name,real); return calls
 def edited(self,data):
  out=bytearray(data); out[1000:1000]=b'inserted line\n'*4; out[2_000_000:2_010_000]=os.urandom(10_000); return bytes(out)
 def test_changed_parts_only_go_up_and_come_down(self):
  data=self.files(); client.push(self.a,'first'); client.pull(self.b)
  new=self.edited(data['big1.bin']); (self.a/'big1.bin').write_bytes(new)
  up=self.spy('delta_upload'); bodies=self.spy('delta_encode'); self.log.clear()
  client.push(self.a,'second')
  self.assertEqual(up,[True]); self.assertLess(len(bodies[0][0]),40_000)   # about 10 KB changed out of 3 MiB
  self.assertEqual(store.get_project(self.project)['manifest']['big1.bin'],sha(new))
  down=self.spy('delta_download'); self.log.clear(); client.pull(self.b)
  self.assertEqual(down,[True]); self.assertEqual((self.b/'big1.bin').read_bytes(),new)
  self.assertEqual(len(self.calls('POST','/api/blob/')),1); self.assertEqual(self.calls('GET','/api/blob/'),[])   # one ranges request, no whole download
  self.assertFalse((self.b/'.aihub'/'staging').exists()); self.assertFalse((self.b/'.aihub'/'partial').exists())
 def test_a_file_that_changed_completely_moves_whole(self):
  data=self.files(); client.push(self.a,'first'); client.pull(self.b)
  new=os.urandom(len(data['big2.bin'])); (self.a/'big2.bin').write_bytes(new)
  up=self.spy('delta_upload'); client.push(self.a,'second'); self.assertEqual(up,[False])
  down=self.spy('delta_download'); client.pull(self.b); self.assertEqual(down,[False]); self.assertEqual((self.b/'big2.bin').read_bytes(),new)
 def test_an_older_hub_without_changed_parts_gets_whole_files(self):
  data=self.files(); client.push(self.a,'first'); client.pull(self.b)
  new=self.edited(data['big1.bin']); (self.a/'big1.bin').write_bytes(new)
  sign=self.server.DEVICE.pop('blob_signature'); self.addCleanup(self.server.DEVICE.__setitem__,'blob_signature',sign); client._NO_DELTA.clear(); self.addCleanup(client._NO_DELTA.clear)
  up=self.spy('delta_upload'); client.push(self.a,'second'); self.assertEqual(up,[False])
  self.log.clear(); client.pull(self.b); self.assertEqual((self.b/'big1.bin').read_bytes(),new); self.assertEqual(len(self.calls('GET','/api/blob/')),1)
 def test_a_file_edited_while_its_changed_parts_go_up_is_reported(self):
  data=self.files(); client.push(self.a,'first')
  (self.a/'big1.bin').write_bytes(self.edited(data['big1.bin'])); real=client.delta_encode
  def edit_then_encode(path,sig):   # the file changes after the scan that hashed it, before its changed parts are read
   path.write_bytes(self.edited(self.edited(data['big1.bin']))); return real(path,sig)
  client.delta_encode=edit_then_encode; self.addCleanup(setattr,client,'delta_encode',real)
  with self.assertRaisesRegex(RuntimeError,'File changed during push'): client.push(self.a,'racy')
 def test_a_wrong_assembly_falls_back_to_the_whole_file(self):
  data=self.files(); client.push(self.a,'first'); client.pull(self.b)
  new=self.edited(data['big2.bin']); (self.a/'big2.bin').write_bytes(new); client.push(self.a,'second')
  real=client.delta_locate; client.delta_locate=lambda path,sig: [0 if at is not None else None for at in real(path,sig)]   # every block "found" at byte 0
  self.addCleanup(setattr,client,'delta_locate',real)
  down=self.spy('delta_download'); client.pull(self.b)
  self.assertEqual(down,[False]); self.assertEqual((self.b/'big2.bin').read_bytes(),new)
  self.assertEqual([p for p in os.listdir(self.b/'.aihub') if p in ('staging','partial')],[])
 def test_sync_fetches_only_the_changed_parts_and_keeps_local_edits(self):
  data=self.files(); client.push(self.a,'first'); client.pull(self.b)
  new=self.edited(data['big2.bin']); (self.a/'big2.bin').write_bytes(new); client.push(self.a,'hub side')
  (self.b/'small.txt').write_bytes(b'edited here')
  down=self.spy('delta_download'); client.sync(self.b)
  self.assertEqual(down,[True]); self.assertEqual((self.b/'big2.bin').read_bytes(),new); self.assertEqual((self.b/'small.txt').read_bytes(),b'edited here')
