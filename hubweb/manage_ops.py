"""The operations of Rename, move, copy and remove files (hub 1.299.0; hubstore/file_moves.py, static/js/file-manage.js, docs/file-editor.md).

The changes themselves are ordinary saves (patch_files, or propose_change where changes wait for review). Here are only two reads, with the rights of read_file:
file_mentions, and zip_pick, which keeps a choice of paths for a few minutes so that the browser can download them as one ZIP with an ordinary address
(/api/project/<id>/<revision>/zip?pick=<pick>, hubweb/archive.py). A pick is a list of paths in this process's memory and gives no access: the
download checks who asks as it does for the whole revision."""
import secrets, threading, time
import store

ZP_MAX=200; ZP_PATHS=5000; ZP_SECONDS=600; ZP_CHARS=1_000_000
_picks={}; _lock=threading.Lock()   # pick -> (when, project, revision, set of paths)

def zip_pick(project_id: str,revision: int,paths: list[str]):
 """Files (and folders, ending in /) of a revision to download as one ZIP: gives {pick, files}. The pick is good for ten minutes."""
 if not isinstance(paths,list) or not paths or len(paths)>ZP_PATHS or any(not isinstance(p,str) or not p for p in paths) or sum(map(len,paths))>ZP_CHARS: raise ValueError(f'paths is a list of 1 to {ZP_PATHS} files or folders')
 manifest=store.get_project(project_id,revision,False)['manifest']; folders=tuple(p for p in paths if p.endswith('/')); want=set(paths)
 chosen=frozenset(p for p in manifest if p in want or folders and p.startswith(folders))
 if not chosen: raise ValueError('None of these files are in this revision')
 pick=secrets.token_urlsafe(12); now=time.monotonic()
 with _lock:
  for k in [k for k,v in _picks.items() if now-v[0]>ZP_SECONDS]: del _picks[k]
  while len(_picks)>=ZP_MAX: del _picks[min(_picks,key=lambda k:_picks[k][0])]
  _picks[pick]=(now,project_id,revision,chosen)
 return dict(pick=pick,files=len(chosen))
def zip_picked(pick,project_id,revision,manifest):
 """The part of a revision's manifest that a pick names. A pick that ran out, or is for something else, is refused."""
 with _lock: got=_picks.get(pick)
 if not got or time.monotonic()-got[0]>ZP_SECONDS or got[1:3]!=(project_id,revision): raise ValueError('This download has run out. Choose the files again.')
 return {p:h for p,h in manifest.items() if p in got[3]}

OPS=dict(file_mentions=store.file_mentions,zip_pick=zip_pick)
