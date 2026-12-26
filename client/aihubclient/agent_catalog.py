"""Which agents and models this computer has, for the board's leader and worker lists (hub 1.64.0).

Moved out of aihub.py in client aihub-1.57.0, unchanged. Each function takes `hub`, the running aihub program, and reads its settings and
helpers through it, so tests can patch them on aihub; aihub.py keeps both names.
"""
import contextlib
import hashlib
import json
import sys
import time
from pathlib import Path


def agent_catalog(hub):
 """The agents installed here, each with its name, the models it offers here and whether it can run a task with nobody there, for the board's
 leader and worker lists (hub 1.64.0): {"claude": {"name": "Claude Code", "models": ["opus", ...], "unattended": true}, ...}. Names and model ids
 only, never paths, keys or settings. Kept within the hub's limits (40 agents, 400 models each, 2000 in all). Best effort: {} without
 modelswitch.py."""
 here=str(Path(hub.__file__).resolve().parent)
 try:
  sys.path.insert(0,here)
  import modelswitch
  from . import tasks, text_runs, effort
  conf=modelswitch.load_config(); out={}; total=0
  for k,spec,_ in modelswitch.detect(conf):
   if not isinstance(k,str) or not hub.AGENT_KEY.fullmatch(k) or len(out)>=40: continue
   models=[]
   with contextlib.suppress(Exception):
    for m in modelswitch.list_models(spec) or []:
     m=str(m).strip()
     if m and len(m)<=120 and m.isprintable() and m not in models and len(models)<400 and total+len(models)<2000: models.append(m)
   total+=len(models)
   unattended=False
   with contextlib.suppress(Exception): unattended=bool(modelswitch.headless_argv(spec,{'agent':k,'model':''},''))
   name=''.join(ch for ch in str(spec.get('name') or k) if ch.isprintable())[:60].strip()
   out[k]={'name':name,'models':models,'unattended':unattended}
   try:   # aihub-1.96.0: whether it can write a text with every tool shut off (text_runs.py, hub 1.252.0; an older hub skips it)
    if text_runs.can(modelswitch,k,spec,tasks.options(hub)): out[k]['text']=True
   except text_runs.Unsure: out[k]['text']='unsure'   # it gave no answer: report_agent_models asks again soon
   except Exception: pass
   with contextlib.suppress(Exception):   # aihub-1.98.0: whether it can be told how hard to think (effort.py, hub 1.268.0; an older hub skips it)
    if unattended and effort.can(hub,modelswitch,k,spec): out[k]['thinks']=True
  return out
 except Exception: return {}
 finally:
  with contextlib.suppress(ValueError): sys.path.remove(here)
def report_agent_models(hub,force=False,version=''):
 """Tell the hub which agents and models this computer has (agent_models_report, hub 1.64.0). Looks again at most once an hour (listing OpenCode's
 models runs `opencode models`), and sends when the list changed or a day has passed; force (enrollment) sends now. Quiet for a day on a hub
 older than 1.64.0. version: the hub's own, as it says at check-in (aihub-1.98.0): a hub that was updated or put back keeps other things of this than
 the one before, so it looks and sends at once. Never raises: the receiver goes on either way. Returns what was sent, or None."""
 try:
  path=hub.CONFIG.with_name('agent-models.json'); now=time.time()
  try: st=hub.load(path) if path.exists() else {}
  except (ValueError,OSError): st={}
  if not isinstance(st,dict): st={}
  force=force or bool(version) and version!=st.get('hub')
  if not force and (now<st.get('quiet_until',0) or now-st.get('looked',0)<3600): return None
  cat=hub.agent_catalog(); could=st.get('text') if isinstance(st.get('text'),list) else []; unsure=[k for k,v in cat.items() if isinstance(v,dict) and v.get('text')=='unsure']
  for k in unsure:   # aihub-1.96.0: a computer that just started, a full one: what it could the last time stands, and the next check-in looks again (three times), not one in an hour
   if k in could: cat[k]['text']=True
   else: cat[k].pop('text')
  digest=hashlib.sha256(json.dumps(cat,sort_keys=True).encode()).hexdigest()
  st['unsure']=(st['unsure'] if type(st.get('unsure')) is int else 0)+1 if unsure else 0; st['looked']=0 if 0<st['unsure']<4 else now; st['text']=[k for k,v in cat.items() if isinstance(v,dict) and v.get('text') is True]; sent=None
  if force or digest!=st.get('digest') or now-st.get('sent',0)>86400:
   try:
    hub.api('agent_models_report',_retries=False,_timeout=30,agents=cat)
    st.update(digest=digest,sent=now,hub=version or st.get('hub')); st.pop('quiet_until',None); sent=cat
   except RuntimeError as e:
    if 'Unknown operation' in str(e): st.update(quiet_until=now+86400,hub=version or st.get('hub'))
    else: st['looked']=0; hub.log('Could not report the agents on this computer: '+str(e)[:200])
  hub.save(path,st)
  return sent
 except Exception as e:
  with contextlib.suppress(Exception): hub.log('Could not report the agents on this computer: '+str(e)[:200])
  return None
