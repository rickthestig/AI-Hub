import base64, io, os, re, zipfile
from pathlib import Path
import store

# The hub URL written into client/aihub.py (the setup default) and client/SETUP.md: the default address (hubstore/identity.py) under /ai, which is
# also what release/build_package.py writes into the packaged client files. A bundle swaps it for the address of the hub that made it, so a
# standalone hub (deploy/standalone) hands out clients that point at itself.
CLIENT_DEFAULT=store.DEFAULT_ORIGIN+'/ai'
ORIGIN=store.ORIGIN   # PUBLIC_ORIGIN, or the default address
def hub_url(): return ORIGIN.rstrip('/')+os.environ.get('PUBLIC_PREFIX','/ai').rstrip('/')

def create_device_bundle(label: str,user: str=''):
 """Create a revocable device token and an in-memory client ZIP; no plaintext token is saved on the server. On a multi-user hub `user` makes the
 key another person's (Settings, People); without it the key is the owner's."""
 base_url=hub_url()
 files={name:(Path(__file__).parent/'client'/name).read_bytes().replace(CLIENT_DEFAULT.encode(),base_url.encode()) for name in ('aihub.py','modelswitch.py','SETUP.md','opencode-plugin.js')}
 here=Path(__file__).parent/'client'  # the client package (aihubclient/: prompt handoffs) rides along, so a new computer has all of it
 files.update({f.relative_to(here).as_posix():f.read_bytes() for f in sorted((here/'aihubclient').rglob('*.py'))})
 device=store.tokens_create(label,user)
 try:
  output=io.BytesIO()
  with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
   for name,data in files.items(): archive.writestr(name,data)
   archive.writestr('KEY.txt',device['token']+'\n')
   archive.writestr('README.md',f"""# Agent setup and project handoff

Give the receiving coding agent `aihub.py`, `SETUP.md`, and `KEY.txt`, or the extracted bundle folder. Ask it to follow SETUP.md to connect this device and resume the chosen project.

SETUP.md contains the complete workflow: setup, project selection, work, validation, uploading completed and remaining work, and an early handoff when context is low. The agent should save and verify the handoff before ending its session.

Keep this bundle outside the enrolled project. KEY.txt and this ZIP contain a device access key; do not commit or upload them. Revoke lost-device access through Connect devices.

Portal: {base_url}/
""")
  return {**device,'filename':'ai-workspace-'+(re.sub(r'[^a-z0-9]+','-',label.lower()).strip('-')[:60] or 'device')+'.zip','zip_base64':base64.b64encode(output.getvalue()).decode()}
 except Exception:
  store.tokens_revoke(device['id'])
  raise
