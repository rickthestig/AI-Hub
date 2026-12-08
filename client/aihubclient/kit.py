"""The Agent Kit step of `aihub.py update`: find, pull and reinstall the hub project "AI Hub Agent Kit" on this computer.

Moved out of aihub.py when the client was split (client aihub-1.17.0). Every function takes `hub`, the running aihub
program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...): those are the live values, so tests can
patch them on aihub. aihub.py keeps a function under each of these names that loads this module and passes itself.

The kit's install_kit.py runs on this computer, so which hub project counts as the Agent Kit is decided here, never by its
display name alone (anyone who can create a project could name one "AI Hub Agent Kit"): the project ID pinned in agent.json
"kit_project" (or config.json "kit_project", or `update --kit-project ID`), else a project already enrolled in a kit folder
on this computer, else the one project of that name that is protected in the portal. The ID found is pinned in agent.json
the first time, so a later look-alike project is ignored.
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
def pinned_kit_project(hub):
 """The Agent Kit project ID this computer trusts: agent.json "kit_project", else the device config's "kit_project", or ''."""
 for read in (hub.agent_config,lambda:hub.load(hub.CONFIG)):
  with contextlib.suppress(Exception):
   pid=read().get('kit_project','')
   if isinstance(pid,str) and pid.strip(): return pid.strip()
 return ''
def pin_kit_project(hub,project,overwrite=False):
 """Remember the Agent Kit project ID in agent.json "kit_project" (only when none is pinned yet, unless overwrite), so a look-alike project is never used later."""
 with contextlib.suppress(Exception):
  conf=hub.agent_config()
  if conf.get('kit_project') and not overwrite: return
  if conf.get('kit_project')==project: return
  conf['kit_project']=project; hub.save(hub.AGENT_CONFIG,conf)
def find_kit(hub,projects,kit_project=''):
 """(project, why) for the Agent Kit to use, or (None, message) when no project can be trusted. Never trusts a display name alone."""
 live=[p for p in projects if isinstance(p,dict) and not p.get('archived')]
 pid=(kit_project or '').strip() or hub.pinned_kit_project()
 if pid:
  kit=next((p for p in live if p.get('id')==pid),None)
  return (kit,'pinned') if kit else (None,f'Agent Kit: the pinned project {pid} (agent.json "kit_project") is not on this hub; nothing was changed')
 named=[p for p in live if p.get('name')==hub.KIT_NAME]
 enrolled=[p for p in named if hub.kit_folder(p['id'])]
 if len(enrolled)==1: return enrolled[0],'enrolled'
 if not enrolled:
  for place in (hub.KIT_HOME,Path.home()/'Projects'/'ai-hub-agent-kit'):
   with contextlib.suppress(Exception):
    state_id=hub.load(place/'.aihub'/'state.json').get('project','')
    if isinstance(state_id,str) and state_id and hub.kit_folder(state_id):
     kit=next((p for p in live if p.get('id')==state_id),None)
     if kit: return kit,'enrolled'
 if not named: return None,'Agent Kit: not on this hub'
 guarded=[p for p in named if p.get('protected') is True]
 if len(guarded)==1 and not enrolled: return guarded[0],'protected'
 ids=', '.join(p['id'] for p in named)
 why=(f'{len(named)} projects are named "{hub.KIT_NAME}" ({ids})' if len(named)>1 else f'the project "{hub.KIT_NAME}" ({ids}) is not protected')
 return None,(f'Agent Kit: not installed, because {why} and none is pinned on this computer. Its install_kit.py would run here, so it is '
              'only used when trusted: protect the Agent Kit project in the portal, or pin it with aihub.py update --kit-project <PROJECT_ID> '
              f'(or enroll it once yourself: aihub.py init <PROJECT_ID> in {hub.KIT_HOME}).')
def update_kit(hub,check=False,force=False,kit_project=''):
 """Bring the Agent Kit (the AI Hub rules, workflow skill and memories for coding agents) up to the hub's revision and reinstall it into the agents.
 The kit is downloaded to ~/ai-hub-agent-kit the first time. A folder with local edits is left alone (pull refuses). Its installer comes from the
 hub project, like the client files: whoever can change that project decides what runs here, so protect it in the portal. The project is found by
 its pinned ID, never by name alone (see find_kit). A computer pinned to its client version (`update --pin`) skips the kit too unless force
 (`update --force-kit`). Returns True when the kit was (or, with check, would be) updated."""
 pin=hub.client_pin()
 if pin and not force: print(f'Agent Kit: skipped, this computer stays on {pin} (agent.json "pin_client"). Run aihub.py update --kit-only --force-kit to update the kit anyway.'); return False
 kit,why=hub.find_kit(hub.api('list_projects'),kit_project)
 if not kit: print(why); return False
 root=hub.kit_folder(kit['id']); local=hub.load(root/'.aihub'/'state.json').get('revision',0) if root else 0
 if root and kit['revision']<=local:
  if not check: hub.pin_kit_project(kit['id'],overwrite=bool(kit_project))
  print(f'Agent Kit is up to date (revision {local}, {root})'); return False
 if check: print(f"Agent Kit update available: revision {local} -> {kit['revision']}"+('' if root else f' (not on this computer yet; it goes to {hub.KIT_HOME})')+'. Run: aihub.py update'); return True
 if not root:
  root=hub.KIT_HOME
  if root.exists() and any(root.iterdir()): print(f'Agent Kit: {root} exists and is not the kit project; nothing was changed'); return False
  hub.save(root/'.aihub'/'state.json',{'project':kit['id'],'revision':0,'manifest':{}})
 try:
  with contextlib.redirect_stdout(io.StringIO()): hub.pull(root)  # pull prints the whole checkpoint; one line is enough here
 except RuntimeError as e: print(f'Agent Kit: not updated ({e})'); return False
 hub.pin_kit_project(kit['id'],overwrite=bool(kit_project))
 hub.remember_folder(root)
 print(f"Agent Kit: pulled revision {kit['revision']} into {root}")
 with contextlib.suppress(Exception):
  if hub.load(root/'.aihub'/'state.json').get('project')!=kit['id']: print(f'Agent Kit: {root} is no longer enrolled in {kit["id"]}; the installer was not run'); return True
 installer=root/'install_kit.py'
 if not installer.is_file(): print('Agent Kit: no install_kit.py in it; files pulled only'); return True
 if installer.is_symlink() or installer.resolve().parent!=root.resolve():
  print('Agent Kit: install_kit.py is a symlink or leaves the kit folder; the installer was not run'); return True
 if kit.get('protected') is not True: print(f'Agent Kit: note: project {kit["id"]} is not protected in the portal; anyone who can push to it decides what install_kit.py runs here')
 # Run from the home folder: Claude Code memories then land in the home folder's project, where a session started in ~ reads them.
 # No --aihub: the auto-backup hooks are installed by `aihub.py install <client>` and are not touched here.
 try: r=subprocess.run([sys.executable,str(installer)],cwd=str(Path.home()),capture_output=True,text=True,timeout=300)
 except (OSError,subprocess.SubprocessError) as e: print('Agent Kit: installer did not run: '+str(e)); return True
 out=(r.stdout+r.stderr).strip()
 if r.returncode: print('Agent Kit: installer failed (exit '+str(r.returncode)+'):\n'+out[-2000:]); return True
 changed=[l for l in out.splitlines() if l.startswith(('write ','copy ','remove '))]
 print('Agent Kit installed: '+(', '.join(l.split(' ',1)[1] for l in changed) if changed else 'nothing changed')+'. Restart the agent apps to reload their instructions.')
 return True
