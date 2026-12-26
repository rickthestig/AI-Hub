"""The Agent Kit step of `aihub.py update`: find, pull and reinstall the hub project "AI Hub Agent Kit" on this computer.

Moved out of aihub.py when the client was split (client aihub-1.17.0). Every function takes `hub`, the running aihub
program, and reads its settings and helpers through it (hub.CONFIG, hub.api, ...): those are the live values, so tests can
patch them on aihub. aihub.py keeps a function under each of these names that loads this module and passes itself.

The kit's install_kit.py runs on this computer, so which hub project counts as the Agent Kit is decided here, never by its
display name alone (anyone who can create a project could name one "AI Hub Agent Kit"): the project ID pinned in agent.json
"kit_project" (or config.json "kit_project", or `update --kit-project ID`), else a project already enrolled in a kit folder
on this computer, else the one project of that name that is protected in the portal. The ID found is pinned in agent.json
the first time, so a later look-alike project is ignored.

Hub 1.100.0 (client aihub-1.40.0): the Agent Kit is a plugin that comes with the hub (builtin/plugins/agent-kit). The client asks
the hub first (plugin_computer_get). When the owner turned it off, or did not set it for this computer, nothing is changed here.
A computer that already uses a kit project (pinned, given with --kit-project, or enrolled in a kit folder) keeps using it as before.
Any other computer gets the kit the hub's owner chose: the files that came with the hub release (checked against their SHA-256,
written to plugins/agent-kit beside the client's config, and installed with its install_kit.py), or the project the owner points
the plugin at (pulled as before). An older hub without plugins answers nothing, and the project path runs as it always did.
"""
import base64
import contextlib
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path, PurePosixPath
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
def kit_plugin(hub,files=True):
 """What the hub says about its Agent Kit plugin (hub 1.100.0), or None from a hub without plugins (or that cannot be asked now)."""
 try: r=hub.api('plugin_computer_get',id='agent-kit',files=files)
 except Exception: return None
 return r if isinstance(r,dict) and 'on' in r else None
def has_project_kit(hub,kit_project=''):
 """Whether this computer already uses a kit project: one given now, pinned in agent.json, or a kit folder enrolled here."""
 if (kit_project or '').strip() or hub.pinned_kit_project(): return True
 for place in (hub.KIT_HOME,Path.home()/'Projects'/'ai-hub-agent-kit'):
  with contextlib.suppress(Exception):
   if hub.load(place/'.aihub'/'state.json').get('project'): return True
 return False
def plugin_folder(hub): return hub.CONFIG.parent/'plugins'/'agent-kit'
def kit_rel(hub,name):
 """A path the hub hands out, kept inside the plugin's folder: relative, forward slashes, no '..', no hidden state name."""
 if not isinstance(name,str) or not name or len(name)>200 or '\\' in name or name.startswith('/') or ':' in name: return None
 parts=PurePosixPath(name).parts
 if not parts or any(x in ('','.','..') for x in parts) or parts[0]=='.plugin-state.json': return None
 return Path(*parts)
def install_bundled(hub,plug,check=False,force=False):
 """Write the kit files the hub sent (each checked against its SHA-256) into plugins/agent-kit, remove the ones it no longer sends, and run
 its installer. Unchanged files (the same digest) are left alone. Returns True when the kit was (or, with check, would be) updated."""
 def _kit_targets():
  home=Path.home()
  return {agent: [(home/path).is_file() for path in paths] for agent,paths in {
   '.claude':['.claude/CLAUDE.md','.claude/skills/ai-hub-workflow/SKILL.md'],
   '.codex':['.codex/AGENTS.md','.agents/skills/ai-hub-workflow/SKILL.md'],
   '.config/opencode':['.config/opencode/AGENTS.md','.config/opencode/skills/ai-hub-workflow/SKILL.md'],
   '.copilot':['.copilot/copilot-instructions.md']}.items() if (home/agent).is_dir()}
 
 root=plugin_folder(hub); state_file=root/'.plugin-state.json'
 try: old=json.loads(state_file.read_text(encoding='utf-8'))
 except (OSError,ValueError): old={}
 digest=plug.get('digest','')
 if (not force and digest and old.get('digest')==digest and old.get('installed')
     and old.get('targets')==_kit_targets() and old.get('files')
     and all(kit_rel(hub,name) and (root/name).is_file() for name in old['files'])):
  print(f"Agent Kit is up to date (version {plug.get('version','?')} from the hub, {root})")
  signed=hub.signed_updates()
  if signed and not check: signed.seen(hub,{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in old['files']},'kit')   # aihub-1.100.0
  return False
 if not check and not isinstance(plug.get('files'),dict): plug=kit_plugin(hub,files=True) or {}
 if check: print(f"Agent Kit update available: version {old.get('version','none')} -> {plug.get('version','?')} (from the hub). Run: aihub.py update"); return True
 files=plug.get('files')
 if not isinstance(files,dict) or not files: print('Agent Kit: the hub sent no files; nothing was changed'); return False
 run=kit_rel(hub,plug.get('run',''))
 if run is None or len(run.parts)!=1 or str(run) not in files: print('Agent Kit: the hub named no installer among its files; nothing was changed'); return False
 data={}
 for name,f in files.items():
  rel=kit_rel(hub,name)
  if rel is None or not isinstance(f,dict): print(f'Agent Kit: the hub sent an unsafe file name ({str(name)[:80]}); nothing was changed'); return False
  try: raw=base64.b64decode(f.get('data',''),validate=True)
  except ValueError: print(f'Agent Kit: {name} did not arrive whole; nothing was changed'); return False
  if hashlib.sha256(raw).hexdigest()!=f.get('hash'): print(f'Agent Kit: {name} does not match its hash; nothing was changed'); return False
  data[rel]=raw
 signed=hub.signed_updates()   # aihub-1.100.0: its installer runs here, so where updates must be signed the kit must be too
 made=signed and signed.check(hub,{name:hashlib.sha256(data[kit_rel(hub,name)]).hexdigest() for name in files},'kit')
 root.mkdir(parents=True,exist_ok=True)
 if root.is_symlink(): print(f'Agent Kit: {root} is a symlink; nothing was changed'); return False
 base=root.resolve()
 for rel,raw in data.items():
  dest=root/rel
  dest.parent.mkdir(parents=True,exist_ok=True)
  if dest.is_symlink() or (base not in dest.resolve().parents): print(f'Agent Kit: {rel} would leave {root}; stopped'); return False
  if not dest.exists() or dest.read_bytes()!=raw: dest.write_bytes(raw)
 for name in old.get('files') or []:
  rel=kit_rel(hub,name)
  if rel is None or rel in data: continue
  gone=root/rel
  with contextlib.suppress(OSError):
   if not gone.is_symlink() and base in gone.resolve().parents: gone.unlink()
 state=dict(version=plug.get('version',''),digest=digest,files=sorted(str(PurePosixPath(*r.parts)) for r in data),installed=False)
 state_file.write_text(json.dumps(state,indent=1),encoding='utf-8')
 print(f"Agent Kit: version {plug.get('version','?')} from the hub written to {root}")
 ok=run_installer(hub,root/run)
 if not ok: raise RuntimeError('Agent Kit installation failed. Retry with update --kit-only.')
 if made: signed.took(hub,made,'kit')
 state['targets']=_kit_targets(); state['installed']=True; state_file.write_text(json.dumps(state,indent=1),encoding='utf-8')
 return True
def run_installer(hub,installer):
 """Run the kit's install_kit.py from the home folder and print what it changed. Returns True when it ran and succeeded."""
 # Run from the home folder: Claude Code memories then land in the home folder's project, where a session started in ~ reads them.
 # No --aihub: the auto-backup hooks are installed by `aihub.py install <client>` and are not touched here.
 try: r=subprocess.run([sys.executable,str(installer)],cwd=str(Path.home()),capture_output=True,text=True,timeout=300)
 except (OSError,subprocess.SubprocessError) as e: print('Agent Kit: installer did not run: '+str(e)); return False
 out=(r.stdout+r.stderr).strip()
 if r.returncode: print('Agent Kit: installer failed (exit '+str(r.returncode)+'):\n'+out[-2000:]); return False
 changed=[l for l in out.splitlines() if l.startswith(('write ','copy ','remove '))]
 print('Agent Kit installed: '+(', '.join(l.split(' ',1)[1] for l in changed) if changed else 'nothing changed')+'. Restart the agent apps to reload their instructions.')
 return True
def update_kit(hub,check=False,force=False,kit_project=''):
 """Bring the Agent Kit (the AI Hub rules, workflow skill and memories for coding agents) up to the hub's revision and reinstall it into the agents.
 The kit is downloaded to ~/ai-hub-agent-kit the first time. A folder with local edits is left alone (pull refuses). Its installer comes from the
 hub project, like the client files: whoever can change that project decides what runs here, so protect it in the portal. The project is found by
 its pinned ID, never by name alone (see find_kit). A computer pinned to its client version (`update --pin`) skips the kit too unless force
 (`update --force-kit`). Returns True when the kit was (or, with check, would be) updated."""
 pin=hub.client_pin()
 if pin and not force: print(f'Agent Kit: skipped, this computer stays on {pin} (agent.json "pin_client"). Run aihub.py update --kit-only --force-kit to update the kit anyway.'); return False
 own=has_project_kit(hub,kit_project); pin_it=True
 plug=kit_plugin(hub,files=False)
 if plug is not None:   # hub 1.100.0: the Agent Kit is a plugin the owner turns on, off or points at a project
  if not plug.get('on'): print('Agent Kit: skipped: '+str(plug.get('why') or 'turned off on the hub')); return False
  if not own:
   if plug.get('source')=='project' and plug.get('project'): kit_project=plug['project']; pin_it=False
   else:
    try: return install_bundled(hub,plug,check,force)
    except RuntimeError as e:
     if type(e).__name__!='Unsigned': raise
     print('Agent Kit: '+str(e)); return False   # aihub-1.100.0: it waits, and the client that came with it stays
 if hub.signed_updates() and hub.client_part('update_signing').trusted(hub):   # aihub-1.100.0: a signature covers the kit that comes with the hub, never a project's files
  print('Agent Kit: left as it is. This computer takes signed updates only, and a kit that comes from a project is not signed. The one that comes with the hub is (Settings, Plugins).'); return False
 kit,why=hub.find_kit(hub.api('list_projects'),kit_project)
 if not kit: print(why); return False
 root=hub.kit_folder(kit['id']); local=hub.load(root/'.aihub'/'state.json').get('revision',0) if root else 0
 if root and kit['revision']<=local:
  if not check and pin_it: hub.pin_kit_project(kit['id'],overwrite=bool(kit_project))
  print(f'Agent Kit is up to date (revision {local}, {root})'); return False
 if check: print(f"Agent Kit update available: revision {local} -> {kit['revision']}"+('' if root else f' (not on this computer yet; it goes to {hub.KIT_HOME})')+'. Run: aihub.py update'); return True
 if not root:
  root=hub.KIT_HOME
  if root.exists() and any(root.iterdir()): print(f'Agent Kit: {root} exists and is not the kit project; nothing was changed'); return False
  hub.save(root/'.aihub'/'state.json',{'project':kit['id'],'revision':0,'manifest':{}})
 try:
  with contextlib.redirect_stdout(io.StringIO()): hub.pull(root)  # pull prints the whole checkpoint; one line is enough here
 except RuntimeError as e: print(f'Agent Kit: not updated ({e})'); return False
 if pin_it: hub.pin_kit_project(kit['id'],overwrite=bool(kit_project))
 hub.remember_folder(root)
 print(f"Agent Kit: pulled revision {kit['revision']} into {root}")
 with contextlib.suppress(Exception):
  if hub.load(root/'.aihub'/'state.json').get('project')!=kit['id']: print(f'Agent Kit: {root} is no longer enrolled in {kit["id"]}; the installer was not run'); return True
 installer=root/'install_kit.py'
 if not installer.is_file(): print('Agent Kit: no install_kit.py in it; files pulled only'); return True
 if installer.is_symlink() or installer.resolve().parent!=root.resolve():
  print('Agent Kit: install_kit.py is a symlink or leaves the kit folder; the installer was not run'); return True
 if kit.get('protected') is not True: print(f'Agent Kit: note: project {kit["id"]} is not protected in the portal; anyone who can push to it decides what install_kit.py runs here')
 run_installer(hub,installer)
 return True
