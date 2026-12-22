"""Which paths the sync client brings to computers. The hub itself stores more than that (hubstore/formats.py clean_path): an agent may save
dist/index.html or a name Windows cannot store. Computers never send such paths and skip them when they pull, so a save that adds one says so in its
warnings. The client holds the same rule (client/aihubclient/sync_rules.py path_problem); hub_tests/folder_sync_cases.py compares the two."""
from hubstore.formats import _short_alias
from hubstore.save_hooks import register_check

# aihub.py SKIP: folders (and files) of these names stay out of every project folder's sync, at any depth.
SKIP=('.git','.aihub','.ssh','.aws','node_modules','__pycache__','.venv','venv','dist','build','.next','.vs')
PRIVATE=('.git','.aihub','.ssh','.aws')
RESERVED={'CON','PRN','AUX','NUL',*(f'{p}{n}' for p in ('COM','LPT') for n in range(1,10))}
SHOWN=8

def computer_skips(name):
 """None when computers hold this path, else (the part it is about, why not), as the client's path_problem says it."""
 parts=name.split('/')
 try: name.encode('utf-8')
 except UnicodeEncodeError: return name.encode('utf-8','backslashreplace').decode(),'its name is not valid text'
 if not name or name.startswith('/') or any(p in ('','.','..') for p in parts): return name,'not a path inside the project'
 if len(name)>500: return name,'its path is longer than 500 characters'
 for i,part in enumerate(parts):
  where='/'.join(parts[:i+1])+('/' if i<len(parts)-1 else ''); lo=part.lower()
  if lo in SKIP: return where,('private' if lo in PRIVATE else f'"{lo}" is kept for generated files')
  if lo.startswith('.env') or lo in ('id_rsa','id_ed25519','credentials.json') or lo.endswith(('.key','.pem')): return where,'may hold passwords or keys'
  if part.endswith((' ','.')) or any(c in part for c in '\\:<>"|?*\x00') or part.split('.')[0].upper() in RESERVED: return where,'Windows cannot store this name'
  if _short_alias(part): return where,'Windows reads this name as a private file or folder'
 return None

@register_check
def _warn(c,project_id,base_manifest,new_manifest,holder,settings):
 """A save that adds files computers will not get still goes through, with a warning that names them."""
 out={}
 for name in new_manifest:
  if name not in base_manifest:
   found=computer_skips(name)
   if found: out[found[0]]=found[1]
 if not out: return []
 names=sorted(out); more=len(names)-SHOWN
 return ['Saved on the hub, but the sync client does not bring these to computers: '+', '.join(f'{n} ({out[n]})' for n in names[:SHOWN])+(f' and {more} more' if more>0 else '')]
