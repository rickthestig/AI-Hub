"""Half-written backup files (hub 1.228.0). A backup, or a copy of one, is written beside the others under a .partial- name and takes its own
name only when it is whole. A hub killed in the middle (a power cut, an update that did not wait) left that file, as large as the database, and
nothing ever removed it: a few of them fill a disk.

In the hub's own folders the writer holds a lock on the file (flock), which ends with its process however it ends, so a file named
.partial-w... that nobody holds is left over and goes at once. A lock is no good on a network share: SMB makes it one on every byte of the file,
which stops the writer itself, since the copy (or SQLite) writes through a descriptor of its own. So a copy to a folder you gave takes none, and
neither does a backup folder where a trial write under the lock fails: those files are named .partial-t<when it began>... and go once they began,
and were last touched, more than PARTIAL_IDLE ago. So do files an older hub wrote (.partial-...), by their last touch. partials_tidy runs when
the hub starts, in the hub's own folders; every backup and copy tidies the folder it writes to first."""
import contextlib, errno, os, re, secrets, time
try: import fcntl
except ImportError: fcntl=None   # no such locks on Windows
PARTIAL_IDLE=3600
PARTIAL_RE=re.compile(r'(\.partial-(w|t[0-9a-f]{8})?[0-9a-f]{8}(?:\.aihb)?)(-journal|-wal|-shm)?')   # the last part: what SQLite keeps beside a file it writes
_WRITING=set()   # what this process is writing now

def _writable_beside(path):
 """Raise OSError when the lock held on this new, empty file keeps out the one who is to write it: a write and a lock as SQLite makes them,
 through another descriptor. Leaves the file empty."""
 with open(path,'r+b',buffering=0) as f:
  fcntl.lockf(f,fcntl.LOCK_EX|fcntl.LOCK_NB); f.write(b'x'); os.fsync(f.fileno()); f.truncate(0); fcntl.lockf(f,fcntl.LOCK_UN)
@contextlib.contextmanager
def partial_file(folder,suffix='',share=False):
 """A name in folder to write to, held while it is written; whatever is still there at the end (not moved to its real name) is removed.
 share: the folder may be on a network share, so no lock is taken."""
 held=None; path=folder/(f'.partial-t{int(time.time()):08x}'+secrets.token_hex(4)+suffix)
 if fcntl and not share:
  locked=folder/('.partial-w'+secrets.token_hex(4)+suffix); held=open(locked,'xb')
  try:
   fcntl.flock(held,fcntl.LOCK_EX|fcntl.LOCK_NB)
   if os.stat(locked).st_ino!=os.fstat(held.fileno()).st_ino: raise OSError('taken away')
   _writable_beside(locked); path=locked
  except OSError:   # a disk without locks, or one where they keep the writer out: a name that goes by its age
   held.close(); held=None
   with contextlib.suppress(OSError): locked.unlink()
 _WRITING.add(str(path))
 try: yield path
 finally:
  for beside in ('','-journal','-wal','-shm'):
   with contextlib.suppress(OSError): path.with_name(path.name+beside).unlink()
  if held: held.close()
  _WRITING.discard(str(path))
def _left_over(path,now):
 """Whether nobody writes this partial file any more."""
 if str(path) in _WRITING: return False
 how=PARTIAL_RE.fullmatch(path.name).group(2) or ''
 if how[:1]=='t' and now-int(how[1:],16)<=PARTIAL_IDLE: return False   # by this computer's clock: the share's may be hours off
 if fcntl and how=='w':
  try:
   with open(path,'r+b') as f: fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
   return True
  except FileNotFoundError: return True
  except OSError as e:
   if e.errno in (errno.EWOULDBLOCK,errno.EACCES): return False   # held: a backup is being written, here or in another process
 try: return now-path.stat().st_mtime>PARTIAL_IDLE
 except FileNotFoundError: return True
def partials_sweep(folder,now=None):
 """Remove the partial files nobody writes any more in one folder. Returns how many. Never raises for a folder or file it cannot reach."""
 now=now or time.time(); gone=0; known={}
 try: files=sorted(folder.iterdir())
 except OSError: return 0
 for f in files:
  m=PARTIAL_RE.fullmatch(f.name)
  if not m: continue
  try:
   base=f.with_name(m.group(1))
   if base.name not in known: known[base.name]=_left_over(base,now)
   if known[base.name] and (not m.group(3) or now-f.stat().st_mtime>PARTIAL_IDLE or f.with_name(m.group(1)) in files): f.unlink(); gone+=1
  except OSError: continue
 return gone
def partials_tidy():
 """Background, once when the hub starts: the leftovers in the backup folder, in the outbox, and in the folders where a copy is encrypted or a
 backup is opened for its test. Not in the folders off-disk copies go to: a network share that hangs would hold up the backups and all that
 comes after them, so offsite_targets.deliver tidies each one just before it writes there."""
 from hubstore import backup_full, offsite, offsite_targets   # here, not at the top: they import this module
 from hubstore.settings import BACKUP_DIR
 gone=partials_sweep(BACKUP_DIR)+partials_sweep(offsite_targets.OUTBOX)
 old=time.time()-PARTIAL_IDLE
 for lock,work in ((offsite._RUN,offsite.WORK),(backup_full._TEST_LOCK,backup_full.TEST_WORK)):   # these folders are emptied at the next run, which may never come
  if lock.acquire(blocking=False):
   try:
    for f in (work.iterdir() if work.is_dir() else ()):
     with contextlib.suppress(OSError):
      if f.is_file() and f.stat().st_mtime<old: f.unlink(); gone+=1
   finally: lock.release()
 if gone: print(f'Removed {gone} half-written backup file{"" if gone==1 else "s"} left by a hub that stopped in the middle of a backup',flush=True)
 return gone
