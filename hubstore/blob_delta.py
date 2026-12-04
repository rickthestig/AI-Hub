"""Changed parts only (hub 1.39.0, client aihub-1.20.0): a computer sends or fetches just the blocks of a file that differ from a copy the
other side already holds, instead of the whole file.

The hub cuts a stored file into equal blocks and gives each a fingerprint (blob_signature): a rolling checksum (Adler-32) that the client can
slide one byte at a time, and a strong hash (BLAKE2b, 8 bytes) to confirm a match. The client does the searching, so the hub never compares
files itself:
  - push: the client asks for the fingerprints of the hub's copy of the file it changed (the base), finds which of the base's blocks its new
    file still contains, and sends a delta: "copy these bytes of the base" and the new bytes in between (blob_delta_put, a PUT of
    /api/blob/<new hash>?base=<base hash>). The hub builds the new file from the base and the delta, checks it against its SHA-256 and stores
    it like any other upload; the save then refers to it by hash.
  - pull and sync: the client asks for the fingerprints of the hub's new file, finds those blocks in the old copy it has on disk, and fetches
    only the missing byte ranges (read_ranges, a POST of /api/blob/<hash>/ranges). It assembles the file and checks its SHA-256.
Every result is checked against the file's SHA-256, so a wrong match can only cost a fallback to the whole file, never a wrong file.
New tables: none.
"""
import base64, bisect, hashlib, os, shutil, struct, tempfile, time, zlib
from hubstore.access import allowed_hashes
from hubstore.blobs import MAX_BLOB, _blob_rows, _check_hash, _sizes, put_blob_file
from hubstore.db import connect
from hubstore.lookups import _restricted
from hubstore.parts import blob_finish, blob_part_put
from hubstore.settings import DATA, LOW_DISK

DELTA_MAGIC=b'AIHD1'          # first bytes of a delta body
DELTA_MAX=32*1024*1024        # largest delta body: a bigger change is cheaper to send whole (the client does)
RANGES_MAX=64*1024*1024       # most bytes one ranges request returns; the client asks in batches
RANGES_COUNT=100000           # most ranges in one request
SIG_MIN_BLOCK=2048; SIG_MAX_BLOCK=1<<20; SIG_MAX_BLOCKS=65536
STORE_PART=32*1024*1024       # a rebuilt file larger than one database value is stored in parts of this size
def block_size(size):
 """The block size for a file of this many bytes: about its square root, as a power of two from 2 KiB to 128 KiB (larger only to keep a very
 large file under SIG_MAX_BLOCKS blocks). Smaller blocks find more of a changed file; larger ones keep the fingerprints short."""
 b=SIG_MIN_BLOCK
 while b*b<size and b<128*1024: b*=2
 while size>b*SIG_MAX_BLOCKS and b<SIG_MAX_BLOCK: b*=2
 return b
def _visible(device_id,h):
 """A key may use a stored file it can already read (a restricted key or another person's key: only files in its projects or that it uploaded)."""
 if device_id and h not in allowed_hashes(device_id,[h]): raise ValueError('Blob not found')
class BlobReader:
 """Random access to a stored file (one blobs row, or the parts of a file stored in parts) through one database connection."""
 def __init__(self,h):
  self.c=connect(); self.rows=_blob_rows(self.c,h); self.starts=[]; at=0
  for table,rowid in self.rows:
   self.starts.append(at); at+=self.c.execute(f'SELECT length(data) FROM {table} WHERE rowid=?',(rowid,)).fetchone()[0]   # table: blobs or big_parts
  self.size=at; self.open=None
  if not self.rows: self.close(); raise ValueError('Blob not found')
 def read(self,start,length,chunk=1<<20):
  """Yield `length` bytes from `start` on, in pieces of at most `chunk` bytes."""
  if start<0 or length<0 or start+length>self.size: raise ValueError('Range is outside the file')
  while length>0:
   i=bisect.bisect_right(self.starts,start)-1; table,rowid=self.rows[i]
   if not self.open or self.open[0]!=i:
    if self.open: self.open[1].close()
    self.open=(i,self.c.blobopen(table,'data',rowid,readonly=True))
   blob=self.open[1]; blob.seek(start-self.starts[i])
   end=self.starts[i+1] if i+1<len(self.starts) else self.size
   take=min(length,end-start,chunk); data=blob.read(take)
   if len(data)!=take: raise ValueError('Stored file is shorter than expected')
   yield data; start+=take; length-=take
 def close(self):
  if self.open: self.open[1].close(); self.open=None
  self.c.close()
 def __enter__(self): return self
 def __exit__(self,*a): self.close()
def blob_signature(device_id,hash: str,block: int=0):
 """Device: fingerprints of a stored file's blocks, for sending or fetching only the parts that changed (client aihub-1.20.0 and later).
 block: the block size wanted (a power of two from 2 KiB to 1 MiB), or 0 for the hub's choice. Answers size, block, count and two base64 strings:
 weak (count Adler-32 values, 4 bytes each, big-endian) and strong (count BLAKE2b digests, 8 bytes each). The last block may be shorter."""
 h=_check_hash(hash)
 _visible(device_id,h)
 with BlobReader(h) as r:
  size=r.size
  if block:
   if isinstance(block,bool) or not isinstance(block,int) or block<SIG_MIN_BLOCK or block>SIG_MAX_BLOCK or block&(block-1): raise ValueError('block must be a power of two from 2048 to 1048576')
   if -(-size//block)>SIG_MAX_BLOCKS: block=block_size(size)
  else: block=block_size(size)
  weak=bytearray(); strong=bytearray(); pending=b''
  def add(piece):
   weak.extend(struct.pack('>I',zlib.adler32(piece))); strong.extend(hashlib.blake2b(piece,digest_size=8).digest())
  for data in r.read(0,size,chunk=max(block,1<<20)):
   if pending: data=pending+data
   whole=len(data)//block*block
   for at in range(0,whole,block): add(data[at:at+block])
   pending=data[whole:]
  if pending: add(pending)
 return {'hash':h,'size':size,'block':block,'count':len(weak)//4,'weak':base64.b64encode(bytes(weak)).decode('ascii'),'strong':base64.b64encode(bytes(strong)).decode('ascii')}
def check_ranges(h,ranges):
 """The (start, length) pairs of a ranges request, checked against the stored file: in the file, within RANGES_MAX bytes in all. Returns
 (pairs, total bytes, file size)."""
 if not isinstance(ranges,list) or not ranges or len(ranges)>RANGES_COUNT: raise ValueError(f'ranges must list 1 to {RANGES_COUNT} [start, length] pairs')
 with connect() as c: size=_sizes(c,[_check_hash(h)]).get(h)
 if size is None: raise ValueError('Blob not found')
 out=[]; total=0
 for pair in ranges:
  if not isinstance(pair,(list,tuple)) or len(pair)!=2 or not all(isinstance(v,int) and not isinstance(v,bool) for v in pair): raise ValueError('Each range is [start, length]')
  start,length=pair
  if start<0 or length<=0 or start+length>size: raise ValueError('Range is outside the file')
  total+=length; out.append((start,length))
 if total>RANGES_MAX: raise ValueError(f'Limit: {RANGES_MAX>>20} MiB per ranges request; ask in smaller batches')
 return out,total,size
def range_batches(ranges,limit=4*1024*1024):
 """Split checked (start, length) pairs into batches of at most `limit` bytes, cutting a long range where it must, so the hub streams a ranges
 answer a few MiB at a time."""
 batch=[]; size=0
 for start,length in ranges:
  while length:
   take=min(length,limit-size); batch.append((start,take)); size+=take; start+=take; length-=take
   if size>=limit: yield batch; batch=[]; size=0
 if batch: yield batch
def read_ranges(h,ranges):
 """The bytes of each (start, length) range of a stored file, one after another, from one database connection that is closed before it
 returns (the ranges answer reads each batch in a worker thread)."""
 with BlobReader(h) as r: return b''.join(piece for start,length in ranges for piece in r.read(start,length))
def _ops(body):
 """Parse a delta body: DELTA_MAGIC, then records of b'C' + base offset + length (two unsigned 64-bit big-endian numbers: copy that many
 bytes of the base) or b'L' + length + that many new bytes, then b'E'. Yields ('C', offset, length) and ('L', memoryview)."""
 view=memoryview(body)
 if bytes(view[:len(DELTA_MAGIC)])!=DELTA_MAGIC: raise ValueError('Not a delta (it must start with AIHD1)')
 at=len(DELTA_MAGIC)
 while True:
  if at>=len(view): raise ValueError('Delta ends without its end mark')
  kind=view[at:at+1].tobytes(); at+=1
  if kind==b'E':
   if at!=len(view): raise ValueError('Bytes after the end of the delta')
   return
  if kind==b'C':
   if at+16>len(view): raise ValueError('Delta is cut short')
   offset,length=struct.unpack_from('>QQ',view,at); at+=16
   yield ('C',offset,length)
  elif kind==b'L':
   if at+8>len(view): raise ValueError('Delta is cut short')
   (length,)=struct.unpack_from('>Q',view,at); at+=8
   if length>len(view)-at: raise ValueError('Delta is cut short')
   yield ('L',view[at:at+length]); at+=length
  else: raise ValueError('Unknown record in the delta')
def blob_delta_put(h: str,base: str,size: int,body,device_id=None,limit=None):
 """Build a file from a stored file (`base`) and a delta body (see _ops), check it against its SHA-256 `h` and store it, as if it had been
 uploaded whole. size: the new file's size. limit: the per-file cap (None: a project exempt from the file-size limits). Only the blob
 endpoint calls this, after checking the caller may write the project it names."""
 _check_hash(h); _check_hash(base)
 if isinstance(size,bool) or not isinstance(size,int) or size<0: raise ValueError('Invalid size')
 if limit is not None and size>limit: raise ValueError(f'Limit: {limit>>20} MiB per file')
 with connect() as c:
  stored=bool(_sizes(c,[h]))
 # Already stored and this key may read it: nothing to build. A restricted key that cannot read it yet builds it like any upload, which proves it
 # holds the content and records it as staged by that key (put_blob_file).
 if stored and (not device_id or h in allowed_hashes(device_id,[h])): return {'hash':h,'size':size,'stored':False,'sent':len(body)}
 _visible(device_id,base)
 if shutil.disk_usage(DATA).free<LOW_DISK+2*size: raise ValueError('Low disk space: upload refused')
 fd,tmp=tempfile.mkstemp(dir=str(DATA),prefix='delta-')
 copied=written=0; digest=hashlib.sha256()
 try:
  with os.fdopen(fd,'wb') as out, BlobReader(base) as reader:
   def put(data):
    nonlocal written
    written+=len(data)
    if written>size: raise ValueError('The delta builds a file larger than its size')
    digest.update(data); out.write(data)
   for op in _ops(body):
    if op[0]=='C':
     _,offset,length=op
     if offset+length>reader.size: raise ValueError('The delta copies bytes past the end of the base file')
     for piece in reader.read(offset,length): put(piece)
     copied+=length
    else: put(op[1])
  if written!=size: raise ValueError('The delta builds a file of another size')
  if digest.hexdigest()!=h: raise ValueError('Blob content does not match its hash')
  if stored:   # the content is proven: record it as staged by this restricted key, as put_blob_file does
   with connect() as c:
    if device_id and _restricted(c,device_id): c.execute('INSERT OR IGNORE INTO staged_by VALUES(?,?)',(device_id,h))
  elif size<=MAX_BLOB: put_blob_file(h,tmp,device_id)
  else:
   parts=-(-size//STORE_PART)
   with open(tmp,'rb') as f:
    for seq in range(parts): blob_part_put(h,seq,parts,f.read(STORE_PART),device_id)
   blob_finish(device_id,h)
 finally:
  try: os.unlink(tmp)
  except OSError: pass
 return {'hash':h,'size':size,'stored':True,'copied':copied,'sent':len(body),'at':time.time()}
