"""What the receiver remembers between its looks (client aihub-1.90.0): this computer's last good settings, for while agent.json is damaged,
and what the commands after a pull still owe in each home folder. Every function takes `hub`, the running aihub program.
"""
import contextlib
import json
CONF={}   # what agent_settings last did: 'good' (the settings it wrote down) and 'bad' (the damage it already spoke of)
def agent_settings(hub):
 """agent.json for the receiver and what it starts, which only read it (aihub-1.90.0). While the file is damaged (half written, a typing
 mistake) the last good settings stay in force, from agent.last-good.json beside it, and the log and a note on screen say so. Commands that
 change agent.json read the file itself, so a damaged one is never written over."""
 good=hub.AGENT_CONFIG.with_name('agent.last-good.json')
 try: conf=hub.agent_config()
 except (RuntimeError,ValueError) as e:
  try: conf=hub.load(good)
  except (OSError,ValueError): conf=None
  if not isinstance(conf,dict) or not isinstance(conf.get('projects'),dict): raise RuntimeError(str(e)) from e
  if CONF.get('bad')!=str(e):
   CONF['bad']=str(e); text=f'{e}. This computer keeps using the last good settings until it is fixed.'
   hub.log('AI Hub: '+text)
   if CONF.get('loop'): hub.receiver_notice('AI Hub: '+text)   # the receiver says it on screen, not each run it starts
  return conf
 if CONF.pop('bad',None): hub.log('AI Hub: agent.json can be read again')
 text=json.dumps(conf,sort_keys=True)
 if CONF.get('good')!=(str(good),text) and hub.AGENT_CONFIG.exists():
  with contextlib.suppress(OSError):
   if not good.exists() or json.dumps(_read(hub,good),sort_keys=True)!=text: hub.save(good,conf)
   CONF['good']=(str(good),text)
 return conf
def _read(hub,path):
 try: return hub.load(path)
 except (OSError,ValueError): return None
def after_pull_state(hub,root,change=None):
 """What the after-pull commands of this folder still owe (aihub-1.90.0), .aihub/after-pull.json: {done: the revision they last succeeded
 for, owed: true from before a sync moves the folder until they succeeded for it}. A deploy that failed or was cut off half way is thus done
 again by the next sync of the same revision, where it used to answer "Already at revision N". A folder with no such file owes nothing, so an
 update of the client deploys nothing by itself; nor does a revision this folder saved or pulled by hand."""
 path=root/'.aihub'/'after-pull.json'; got=_read(hub,path); got=got if isinstance(got,dict) else {}
 if change is not None: got.update(change); hub.save(path,got)
 return got
