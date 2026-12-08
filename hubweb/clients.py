"""The client programs this hub carries: their version, their files for `aihub.py update`, and notices added to client answers."""
import hashlib, re
from pathlib import Path

import store

# The client programs this hub was deployed with. `aihub.py update` installs them, so computers no longer need the files copied by hand.
CLIENT_FILES=('aihub.py','modelswitch.py','opencode-plugin.js')
CLIENT_DIR=Path('client')  # where they are, relative to the hub's folder; tests point it at a temporary copy (the deploy gate mounts the source read-only)
def _version(text): return tuple(int(x) for x in re.findall(r'\d+',str(text))[:3])
def client_version():
 try: found=re.search(r"^CLIENT='([^']+)'",(CLIENT_DIR/'aihub.py').read_text(encoding='utf-8'),re.M)
 except OSError: found=None
 return found.group(1) if found else ''
PACKAGE_DIR='aihubclient'  # modules of a split client (client/aihubclient/**/*.py), delivered by aihub-1.12 and later; older clients ignore these names
def package_files():
 """Relative names (aihubclient/x.py) of the client package modules this hub carries (aihubclient/tasks.py: prompt handoffs, since aihub-1.15)."""
 root=CLIENT_DIR/PACKAGE_DIR
 return sorted(f.relative_to(CLIENT_DIR).as_posix() for f in root.rglob('*.py')) if root.is_dir() else []
def client_files(have: dict | None=None):
 """The current client version and its files (text and SHA-256). `have` maps file names to the SHA-256 the caller already has; matching files come back without text.
 A file that names the default hub address names this hub's instead (device_bundle.pointed_here, hub 1.85.0), as in a device ZIP, so an update never
 points a computer at another installation."""
 from device_bundle import pointed_here   # device_bundle imports store only
 out={}
 for name in (*CLIENT_FILES,*package_files()):
  data=pointed_here((CLIENT_DIR/name).read_bytes()); digest=hashlib.sha256(data).hexdigest()
  out[name]=dict(sha256=digest) if isinstance(have,dict) and have.get(name)==digest else dict(sha256=digest,text=data.decode('utf-8'))
 return dict(client=client_version(),files=out)
def client_latest():
 """The client version this hub carries (what `aihub.py update` installs)."""
 return {'client':client_version()}
def _latest(result,info):
 """Tell a registering client which client version this hub carries, and to update when its own is older. A computer pinned to its version
 (agent.json "pin_client", `aihub.py update --pin`) gets no such notice: its owner chose to stay."""
 latest=client_version(); mine=info.get('client','') if isinstance(info,dict) else ''
 if not latest or not isinstance(result,dict): return result
 result=dict(result,latest_client=latest)
 if _version(mine)<_version(latest) and not info.get('client_pin'): result['update']=f'A newer AI Hub client is available ({latest}; this one is {mine or "older"}). Run: python aihub.py update'
 return result
def _noticed(result,device):
 """Clients older than enrollment cannot show a prompt of their own, so the reminder rides on answers their agent reads (checkpoint, get_project)."""
 notice=store.enroll_notice(device) if isinstance(result,dict) else ''
 return dict(result,notice=notice) if notice else result
