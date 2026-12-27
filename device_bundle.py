import base64, io, os, re, urllib.parse, zipfile
from pathlib import Path
import store

# The hub URL written into client/aihub.py (the setup default) and client/SETUP.md: the default address (hubstore/identity.py, a hub on this
# computer) under /ai. Every way this hub hands those files out swaps it for the address of the hub itself (pointed_here): a device ZIP,
# `aihub.py update` (hubweb/clients.py) and the portal's download links (server.py, /client/). So no copy points at another installation.
CLIENT_DEFAULT=store.DEFAULT_ORIGIN+'/ai'
ORIGIN=store.ORIGIN   # PUBLIC_ORIGIN, or the default address
POINTED=('aihub.py','modelswitch.py','SETUP.md','opencode-plugin.js')   # the client files that name the hub's address
def hub_url(): return ORIGIN.rstrip('/')+os.environ.get('PUBLIC_PREFIX','/ai').rstrip('/')
def pointed_here(data: bytes) -> bytes:
 """A client file's bytes with its default hub address made this hub's own (hub 1.85.0)."""
 return data.replace(CLIENT_DEFAULT.encode(),hub_url().encode())

def client_files():
 """{name: bytes} of the whole client, pointed at this hub: the programs, the guide and the aihubclient/ package they load. No key in any of them."""
 here=Path(__file__).parent/'client'
 files={name:pointed_here((here/name).read_bytes()) for name in POINTED}
 files.update({f.relative_to(here).as_posix():f.read_bytes() for f in sorted((here/'aihubclient').rglob('*.py'))})
 return files

# What to type on each system: the README of both ZIPs and the portal's Add a computer steps (static/index.html) say the same.
def _commands(args):
 return f'''    Windows (PowerShell)    py aihub.py {args}
    macOS                   python3 aihub.py {args}
    Linux                   python3 aihub.py {args}
'''
def _plain_flag(url):
 """setup refuses plain HTTP to another computer unless told (hub_url_problem in client/aihubclient/signin.py)."""
 u=urllib.parse.urlsplit(url)
 return ' --allow-http' if u.scheme=='http' and (u.hostname or '') not in ('localhost','127.0.0.1','::1') else ''

CLIENT_ZIP='aihub-client.zip'   # served at /client/aihub-client.zip (server.py ClientFiles), to whoever may download /client/aihub.py
def client_zip() -> bytes:
 """The whole client as a ZIP with no key in it, for the portal's Add a computer. A lone aihub.py cannot run setup: its commands live in
 aihubclient/. The same bytes until the client or the hub's address changes."""
 url=hub_url()
 readme=f"""AI Hub client

This folder connects a computer to your AI Hub at {url}/
It holds no key. The computer gets its own when you approve it.

You need Python 3.11 or newer. On Windows, get it from python.org or the Microsoft Store.

1. Unzip everything into one folder that you keep, outside any project you
   save to the hub, such as a folder named ai-hub-client in your home folder.
   aihub.py needs the aihubclient folder beside it.

2. Open a terminal in that folder and run the line for your system:

{_commands('setup'+_plain_flag(url))}
3. It shows a code and this computer's name. In the portal, open Connect devices,
   Add a computer, enter the code, check the name and approve it. On a hub for a
   team, that is on your own page: Your computers and apps, Add a computer.

4. To save a project to the hub, go to the project's own folder and run these
   (on Windows, py instead of python3, with the full path of aihub.py):

    python3 /path/to/ai-hub-client/aihub.py init "My project" --create
    python3 /path/to/ai-hub-client/aihub.py push --summary "First save"

To check the connection:  python3 aihub.py doctor
To bring the client up to date later:  python3 aihub.py update

SETUP.md is the full guide, written so that a coding agent can follow it too.

macOS: if setup says that the certificate could not be verified, and Python came
from python.org, run "Install Certificates.command" in Applications, Python 3.x.
"""
 output=io.BytesIO()
 with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
  for name,data in {'README.txt':readme.encode('utf-8'),**client_files()}.items():
   info=zipfile.ZipInfo(name,(2026,1,1,0,0,0)); info.compress_type=zipfile.ZIP_DEFLATED; info.external_attr=0o644<<16   # fixed, so the ETag stands for the contents
   archive.writestr(info,data)
 return output.getvalue()

def create_device_bundle(label: str,user: str=''):
 """Create a revocable device token and an in-memory client ZIP; no plaintext token is saved on the server. On a multi-user hub `user` makes the
 key another person's (Settings, People); without it the key is the owner's."""
 base_url=hub_url()
 files=client_files()   # the client package (aihubclient/) rides along: aihub.py does not run without it
 device=store.tokens_create(label,user)
 try:
  output=io.BytesIO()
  with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED) as archive:
   for name,data in files.items(): archive.writestr(name,data)
   archive.writestr('KEY.txt',device['token']+'\n')
   archive.writestr('README.md',f"""# Agent setup and project handoff

Unzip everything into one folder that you keep. `aihub.py` needs the `aihubclient` folder beside it, so copying single files out of this ZIP does not work. The computer needs Python 3.11 or newer.

To connect the computer yourself, open a terminal in that folder and run the line for your system:

{_commands('setup --key-file KEY.txt'+_plain_flag(base_url))}
To have a coding agent do it, give it the whole folder and ask it to follow SETUP.md to connect this device and resume the chosen project.

SETUP.md contains the complete workflow: setup, project selection, work, validation, uploading completed and remaining work, and an early handoff when context is low. The agent should save and verify the handoff before ending its session.

Keep this bundle outside the enrolled project. KEY.txt and this ZIP contain a device access key; do not commit or upload them. Revoke lost-device access through Connect devices.

Portal: {base_url}/
""")
  return {**device,'filename':'ai-workspace-'+(re.sub(r'[^a-z0-9]+','-',label.lower()).strip('-')[:60] or 'device')+'.zip','zip_base64':base64.b64encode(output.getvalue()).decode()}
 except Exception:
  store.tokens_revoke(device['id'])
  raise
