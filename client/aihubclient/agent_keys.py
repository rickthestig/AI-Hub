"""A hub key for each agent on this computer (hub 1.115.0, client aihub-1.56.0): which agent a run serves, which agents get keys, and
asking the hub for the ones still missing. The key a request carries is chosen by agent_token in aihub.py, which every request needs.

Moved out of aihub.py in client aihub-1.57.0, unchanged. Each function takes `hub`, the running aihub program, and reads its settings and
helpers through it (hub.CONFIG, hub.AGENT_KEY_FOR, hub.api, ...), so tests can patch them on aihub; aihub.py keeps the names.
"""
import contextlib
import os
import time


def agent_of_run(hub,explicit=''):
 """Which agent started this program (its MCP bridge or a hook): --agent, AIHUB_AGENT, or the one agent whose own variables are set; '' when unsure."""
 for name in (explicit,os.environ.get('AIHUB_AGENT','')):
  name=str(name or '').strip().lower()
  if name: return name if hub.AGENT_KEY.fullmatch(name) else ''
 found=[a for a,keys in hub.AGENT_SIGNALS.items() if any(os.environ.get(k) for k in keys)]
 return found[0] if len(found)==1 else ''
def hook_agent(hub,mode):
 """The agent a hook mode belongs to: claude-prompt and claude-notify are Claude Code's, opencode-status is OpenCode's."""
 return str(mode or '').split('-',1)[0].lower()
def agent_keys_wanted(hub,cfg=None):
 """The agents this computer gets its own keys for: the integrations this client installed and the agent apps found here."""
 cfg=hub.load(hub.CONFIG) if cfg is None else cfg
 names={str(a).lower() for a in cfg.get('integrations',[])}|{a.split(':',1)[0].lower() for a in hub.detected_agents()}
 return sorted(n for n in names if hub.AGENT_KEY.fullmatch(n))
def agent_keys_ensure(hub,force=False):
 """Ask the hub for a key for each agent here that has none yet (agent_key_issue, hub 1.115.0) and keep it in the config beside the computer's
 key. Runs on enroll, after `aihub.py update`, and at each check-in (cheap: it calls the hub only for an agent with no key). An agent the owner
 revoked here is asked about again at most once a day; a hub older than 1.115.0 is left alone for a day. Never raises. Returns the agents issued."""
 if hub.AGENT_KEY_FOR: return []   # only the computer's own key issues keys (the hub refuses an agent's)
 try:
  state_file=hub.CONFIG.with_name('agent-keys.json'); now=time.time()
  try: state=hub.load(state_file) if state_file.exists() else {}
  except (ValueError,OSError): state={}
  if not isinstance(state,dict): state={}
  if not force and now<state.get('quiet_until',0): return []
  cfg=hub.load(hub.CONFIG); have=cfg.get('agent_keys') if isinstance(cfg.get('agent_keys'),dict) else {}
  later=state.get('later') if isinstance(state.get('later'),dict) else {}
  issued=[]
  for name in hub.agent_keys_wanted(cfg):
   if name in have or (not force and now<later.get(name,0)): continue
   try: r=hub.api('agent_key_issue',_retries=False,_timeout=30,agent=name)
   except RuntimeError as e:
    if 'Unknown operation' in str(e): state['quiet_until']=now+86400; break
    later[name]=now+86400; hub.log(f'No own hub key for {name} on this computer: '+str(e)[:200]); continue
   token=r.get('token') if isinstance(r,dict) else None
   if not isinstance(token,str) or not token.startswith('aih_'): continue
   cfg=hub.load(hub.CONFIG); keys=cfg.get('agent_keys') if isinstance(cfg.get('agent_keys'),dict) else {}
   keys[name]={'id':str(r.get('id',''))[:40],'token':token}; cfg['agent_keys']=keys; hub.save(hub.CONFIG,cfg)   # written before it is ever used
   have=keys; later.pop(name,None); issued.append(name)
  state['later']=later; hub.save(state_file,state)
  if issued: hub.log('AI Hub: own hub keys for '+', '.join(issued)+' on this computer')
  return issued
 except Exception as e:
  with contextlib.suppress(Exception): hub.log('Could not set up agent keys: '+str(e)[:200])
  return []
