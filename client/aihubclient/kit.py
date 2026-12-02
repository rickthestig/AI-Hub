"""The Agent Kit step of `aihub.py update`: find, pull and reinstall the hub project "AI Hub Agent Kit" on this computer.

Moved out of aihub.py when the client was split (client aihub-1.17.0). Every function takes `hub`, the running aihub
program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...): those are the live values, so tests can
patch them on aihub. aihub.py keeps a function under each of these names that loads this module and passes itself.
"""
import contextlib
import io
import subprocess
import sys
from pathlib import Path
def kit_folder(hub,project):
 """The folder on this computer enrolled in the Agent Kit project: the one remembered for it, else ~/ai-hub-agent-kit or ~/Projects/ai-hub-agent-kit."""
 places=[]
 with contextlib.suppress(Exception): places.append(hub.agent_config()['projects'].get(project,{}).get('dir'))
 with contextlib.suppress(Exception): places.append(hub.load(hub.CONFIG.with_name('projects.json')).get(project))
 places+=[hub.KIT_HOME,Path.home()/'Projects'/'ai-hub-agent-kit']
 for place in places:
  if not place: continue
  with contextlib.suppress(Exception):
   if hub.load(Path(place)/'.aihub'/'state.json')['project']==project: return Path(place)
 return None
def update_kit(hub,check=False):
 """Bring the Agent Kit (the AI Hub rules, workflow skill and memories for coding agents) up to the hub's revision and reinstall it into the agents.
 The kit is downloaded to ~/ai-hub-agent-kit the first time. A folder with local edits is left alone (pull refuses). Its installer comes from the
 hub project, like the client files: whoever can change that project decides what runs here, so protect it in the portal. Returns True when the
 kit was (or, with check, would be) updated."""
 kit=next((p for p in hub.api('list_projects') if p.get('name')==hub.KIT_NAME and not p.get('archived')),None)
 if not kit: print('Agent Kit: not on this hub'); return False
 root=hub.kit_folder(kit['id']); local=hub.load(root/'.aihub'/'state.json').get('revision',0) if root else 0
 if root and kit['revision']<=local: print(f'Agent Kit is up to date (revision {local}, {root})'); return False
 if check: print(f"Agent Kit update available: revision {local} -> {kit['revision']}"+('' if root else f' (not on this computer yet; it goes to {hub.KIT_HOME})')+'. Run: aihub.py update'); return True
 if not root:
  root=hub.KIT_HOME
  if root.exists() and any(root.iterdir()): print(f'Agent Kit: {root} exists and is not the kit project; nothing was changed'); return False
  hub.save(root/'.aihub'/'state.json',{'project':kit['id'],'revision':0,'manifest':{}})
 try:
  with contextlib.redirect_stdout(io.StringIO()): hub.pull(root)  # pull prints the whole checkpoint; one line is enough here
 except RuntimeError as e: print(f'Agent Kit: not updated ({e})'); return False
 hub.remember_folder(root)
 print(f"Agent Kit: pulled revision {kit['revision']} into {root}")
 installer=root/'install_kit.py'
 if not installer.is_file(): print('Agent Kit: no install_kit.py in it; files pulled only'); return True
 # Run from the home folder: Claude Code memories then land in the home folder's project, where a session started in ~ reads them.
 # No --aihub: the auto-backup hooks are installed by `aihub.py install <client>` and are not touched here.
 try: r=subprocess.run([sys.executable,str(installer)],cwd=str(Path.home()),capture_output=True,text=True,timeout=300)
 except (OSError,subprocess.SubprocessError) as e: print('Agent Kit: installer did not run: '+str(e)); return True
 out=(r.stdout+r.stderr).strip()
 if r.returncode: print('Agent Kit: installer failed (exit '+str(r.returncode)+'):\n'+out[-2000:]); return True
 changed=[l for l in out.splitlines() if l.startswith(('write ','copy ','remove '))]
 print('Agent Kit installed: '+(', '.join(l.split(' ',1)[1] for l in changed) if changed else 'nothing changed')+'. Restart the agent apps to reload their instructions.')
 return True
