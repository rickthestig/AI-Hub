import base64, io, re, zipfile, os
from pathlib import Path
import store

def create_device_bundle(label: str):
 """Create a revocable device token and an in-memory client ZIP; no plaintext token is saved on the server."""
 files={name:(Path(__file__).parent/'client'/name).read_bytes() for name in ('aihub.py','modelswitch.py','SETUP.md','opencode-plugin.js')}
 base_url=os.environ.get('PUBLIC_ORIGIN','http://localhost:8080').rstrip('/')+'/ai'
 files={name:data.replace(b'http://localhost:8080/ai',base_url.encode()) for name,data in files.items()}
 device=store.tokens_create(label)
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
