"""What agents each computer has, and their models (hub 1.64.0; docs/agent-board.md). The AI Hub client (aihub-1.29.0 or newer) reports, for each
agent it finds installed (Claude Code, Codex, OpenCode, Antigravity, an agent the person described in switch.json ...), its display name, the
models it offers there (Claude Code's aliases, the models OpenCode lists, which include a bridge's models such as a Mistral or GLM model behind a
local OpenAI-compatible bridge, the models in Codex's own config) and whether it can run a task unattended. The board picks its leader and its
workers from these lists, and task routing counts the agents when the short list a client sends at enrollment was cut. Nothing here is a fixed
list of agents or models: every person's computers report their own. New table only (agent_models); a key's rows go with the key."""
import json, re, time
from hubstore.db import connect

AGENT_RE=re.compile(r'[a-z0-9][a-z0-9._-]{0,39}')
CLOUD_AGENTS=('codex-cloud','claude-cloud')   # hub 1.247.0: agents a provider runs in its cloud (hubstore/cloud_agents.py), never one a computer reports as installed
def is_cloud(agent): return agent in CLOUD_AGENTS
AGENTS_MAX=40; MODELS_MAX=400; MODELS_TOTAL=2000; MODEL_MAX=120; NAME_MAX=60
MODEL_OK=re.compile(r'[^\x00-\x1f\x7f]+')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS agent_models(device TEXT NOT NULL REFERENCES tokens(id) ON DELETE CASCADE,agent TEXT NOT NULL,name TEXT NOT NULL DEFAULT '',
  models TEXT NOT NULL DEFAULT '[]',unattended INTEGER NOT NULL DEFAULT 0,at REAL NOT NULL,PRIMARY KEY(device,agent));
 ''')

def _clean(agents):
 """{agent: (name, [models], unattended)} from a report, checked; ValueError when it is off."""
 if not isinstance(agents,dict) or len(agents)>AGENTS_MAX:
  raise ValueError(f'agents: {{agent: {{"name": ..., "models": [...], "unattended": true}}}} for up to {AGENTS_MAX} agents')
 out={}; total=0
 for k,v in agents.items():
  if k in CLOUD_AGENTS: continue   # 1.247.0
  if not isinstance(k,str) or not AGENT_RE.fullmatch(k): raise ValueError('agents: an agent is a short lower-case name such as claude or opencode')
  if isinstance(v,list): v={'models':v}
  if not isinstance(v,dict): raise ValueError(f'agents: {k} is {{"name": ..., "models": [...], "unattended": true}}')
  name=v.get('name') or ''
  if not isinstance(name,str) or len(name)>NAME_MAX or not (not name or MODEL_OK.fullmatch(name)): raise ValueError(f'agents: {k} name is up to {NAME_MAX} characters')
  models=v.get('models') if v.get('models') is not None else []
  if not isinstance(models,list) or len(models)>MODELS_MAX: raise ValueError(f'agents: {k} models is a list of up to {MODELS_MAX} model names')
  seen=[]
  for m in models:
   if not isinstance(m,str) or not m.strip() or len(m.strip())>MODEL_MAX or not MODEL_OK.fullmatch(m.strip()):
    raise ValueError(f'agents: {k} models are names of up to {MODEL_MAX} characters')
   if m.strip() not in seen: seen.append(m.strip())
  total+=len(seen)
  if total>MODELS_TOTAL: raise ValueError(f'agents: up to {MODELS_TOTAL} models in all')
  unattended=v.get('unattended',False)
  if not isinstance(unattended,bool): raise ValueError(f'agents: {k} unattended is true or false')
  out[k]=(name.strip(),seen,unattended)
 return out
def agent_models_report(device_id,agents: dict):
 """Device: report the agents installed on this computer and their models, so the board can offer them as its leader and its workers and hand
 work only to a computer that has the agent (and the model) it asks for. agents: {agent: {"name": "Claude Code", "models": ["opus", ...],
 "unattended": true}}: every agent installed here, the models it offers (empty when it cannot list them) and whether it can run a task with
 nobody there. The whole list replaces the last one. The AI Hub client (aihub-1.29.0 or newer) reports it by itself."""
 if not device_id or device_id=='web': raise ValueError('agent_models_report is for a computer key; the portal reads what computers report')
 got=_clean(agents); now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM tokens WHERE id=?',(device_id,)).fetchone(): raise ValueError('Device not found')
  c.execute('DELETE FROM agent_models WHERE device=?',(device_id,))
  for k,(name,models,unattended) in got.items():
   c.execute('INSERT INTO agent_models VALUES(?,?,?,?,?,?)',(device_id,k,name,json.dumps(models),int(unattended),now))
  from hubstore.text_runs import text_agents_saved
  text_agents_saved(c,device_id,agents,now)   # 1.252.0: which of them can write a text with their tools shut off
  from hubstore.thinking import think_ready_saved
  think_ready_saved(c,device_id,agents,now)   # 1.268.0: which of them can be told how hard to think
 return {'saved':len(got)}
def _catalog(c):
 """{key id: {agent: dict(name, models, unattended)}} of what each key's client last reported."""
 out={}
 for r in c.execute('SELECT device,agent,name,models,unattended FROM agent_models ORDER BY device,agent'):
  try: models=json.loads(r['models'])
  except ValueError: models=[]
  out.setdefault(r['device'],{})[r['agent']]=dict(name=r['name'],models=models if isinstance(models,list) else [],unattended=bool(r['unattended']))
 return out
def model_matches(wanted,models):
 """Whether a model hint names one of these models: the exact id, or an id that contains every word of the hint ("mistral large 4" finds
 vibe/mistral-large-4, "deepseek flash free" finds opencode/deepseek-v4-flash-free), as the client resolves it. True when nothing is wanted.
 Hub 1.104.3: also a full model id whose family is one of these aliases (Claude-Opus-5-5 where Claude Code lists opus, sonnet ...)."""
 wanted=(wanted or '').strip()
 if not wanted: return True
 if wanted in models: return True
 words=wanted.casefold().split()
 return any(all(w in m.casefold() for w in words) for m in models) or bool(_family(wanted,models))
def _family(wanted,models):
 """hub 1.104.3: the alias among these models (opus, sonnet, fable ...) that a full model id names, such as Claude-Opus-5-5 or
 claude-opus-5-5 for Claude Code's opus; '' when none. Only an alias of three or more letters counts, so fable still does not find opus."""
 parts=set(re.split(r'[^a-z0-9]+',(wanted or '').casefold()))
 return next((m for m in models if isinstance(m,str) and m.isalpha() and len(m)>=3 and m.casefold() in parts),'')
def model_to_send(wanted,models):
 """hub 1.104.3: the model hint to hand an agent whose client reports these models. As set when it is one of them or the client finds it
 by its words (client/aihubclient/switch_handoffs.resolve_model works the same way); when it only names an alias's family (the board's
 leader set to Claude-Opus-5-5 where Claude Code lists opus) the full id in lower case, which the client passes on as the agent's --model,
 or the alias itself when the hint is not one id (it has spaces)."""
 wanted=(wanted or '').strip()
 if not wanted or not models or wanted in models: return wanted
 words=wanted.casefold().split()
 if any(all(w in m.casefold() for w in words) for m in models): return wanted
 fam=_family(wanted,models)
 if not fam: return wanted
 return wanted.casefold() if len(words)==1 else fam
