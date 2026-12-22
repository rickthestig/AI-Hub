"""Agent keys (hub 1.115.0, docs/agent-keys.md): each agent on a computer (Claude Code, Codex, OpenCode, ...) signs in with its own key,
issued under that computer's key, instead of all of them sharing the computer's one key.

- The computer's key (the one a person enrolls, once) is the parent. Its AI Hub client (aihub-1.56.0 and later) asks for a key for each agent
  it serves (agent_key_issue) when it enrolls, after `aihub.py update`, and when its receiver starts, and keeps them in its config beside the
  computer's key. The agent's MCP bridge (`aihub.py mcp`) and its hooks (`aihub.py hook claude`, ...) then sign in with the agent's own key.
- An agent key acts as its computer: the same projects, permissions, person, guardrails, networks and longest life, because it signs in as
  the computer's key (tokens.token_auth checks the parent's every rule and the parent's computer signature). What it adds is its own secret:
  * the audit trail names the agent from the key, not from what the caller says it is;
  * one agent's key can be revoked (Settings, Security, Agent security, Agent keys) without touching the computer or its other agents. A revoked
    agent stays blocked: the computer cannot issue itself a new key for that agent until the owner presses Allow again, and the agent is
    turned away (401) rather than falling back to the computer's key;
  * each agent key shows its own last use.
- Limits, said plainly: agents that run as the same user on one computer can read each other's key files, and the computer's own key, from the
  client's config. Agent keys separate what each agent is recorded and revoked as; they do not wall agents off from each other.
- An agent key may not make or replace keys (agent_key_issue, key_rotate_own) or enroll the computer: server.py refuses those with 403.
- Revoking the computer's key revokes its agent keys. Replacing it (key hygiene) moves them, and their blocks, to the new key when the old one
  retires (key_hygiene._retire_in).

Table (new; nothing is added to tokens): agent_keys, one row per issued key. A revoked row stays as the block for that agent on that computer,
with its secret's hash replaced so it matches nothing. Secrets are aih_ keys like a computer's, stored only as their SHA-256."""
import hashlib, re, secrets, time
from hubstore.db import connect

AGENT_NAME_RE=re.compile(r'[a-z0-9][a-z0-9._-]{0,39}')   # the same names the hub takes for agents (hubstore/agent_catalog.py)
AGENT_KEYS_MAX=20   # agents one computer may hold keys for
AGENT_KEY_PREFIX='ak_'
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS agent_keys(id TEXT PRIMARY KEY,parent TEXT NOT NULL,agent TEXT NOT NULL,hash TEXT NOT NULL UNIQUE,created REAL NOT NULL,
  last_seen REAL,revoked REAL,revoked_by TEXT NOT NULL DEFAULT '');
 CREATE INDEX IF NOT EXISTS agent_keys_parent ON agent_keys(parent);
 ''')

def _ak_hash(token): return hashlib.sha256(token.encode()).hexdigest()
def _agent_name(agent):
 if not isinstance(agent,str) or not AGENT_NAME_RE.fullmatch(agent.strip().lower()): raise ValueError('agent: a short name such as claude, codex or opencode (letters, digits, . _ -)')
 return agent.strip().lower()
def _agent_key_auth(c,token_hash,now):
 """For tokens.token_auth: (the parent key's row as token_auth reads it, the agent's name, the agent key's id) for a live agent key, else None."""
 a=c.execute('SELECT id,parent,agent,last_seen FROM agent_keys WHERE hash=? AND revoked IS NULL',(token_hash,)).fetchone()
 if not a: return None
 p=c.execute('SELECT id,fingerprint,last_seen,created FROM tokens WHERE id=? AND (expires IS NULL OR expires>?)',(a['parent'],now)).fetchone()
 if not p: return None
 if a['last_seen'] is None or now-a['last_seen']>60: c.execute('UPDATE agent_keys SET last_seen=? WHERE id=?',(now,a['id']))
 return p,a['agent'],a['id']
def agent_key_of(token):
 """The agent name of a live agent key's secret, or '' (a computer's own key, an app, anything else)."""
 if not isinstance(token,str) or not token.startswith('aih_'): return ''
 with connect() as c:
  r=c.execute('SELECT agent FROM agent_keys WHERE hash=? AND revoked IS NULL',(_ak_hash(token),)).fetchone()
 return r[0] if r else ''

# ---- the computer's own calls --------------------------------------------------------------------------------------------------------------
def agent_key_issue(device_id,agent):
 """Device (the computer's own key, never an agent key): a key for one agent on this computer, its secret returned once (token). It replaces the
 agent's earlier key, which stops at once. Refused while the owner has revoked that agent's key here (blocked: Allow again in the portal), for
 an app or a person's sign-in key, and for a key not yet bound to its computer."""
 name=_agent_name(agent)
 if not isinstance(device_id,str) or device_id.startswith(('oc_','ps_')) or ':' in device_id: raise ValueError("Only a computer's own key issues agent keys")
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  p=c.execute('SELECT id,label,fingerprint FROM tokens WHERE id=?',(device_id,)).fetchone()
  if not p: raise ValueError('Device not found')
  if not p['fingerprint']: raise ValueError("This key is not bound to its computer yet: run aihub.py enroll first")
  if c.execute('SELECT 1 FROM agent_keys WHERE parent=? AND agent=? AND revoked IS NOT NULL',(device_id,name)).fetchone():
   raise ValueError(f"The owner revoked {name}'s key on this computer: they can allow it again in the portal (Settings, Security, Agent security, Agent keys)")
  live=c.execute('SELECT COUNT(DISTINCT agent) FROM agent_keys WHERE parent=? AND agent<>?',(device_id,name)).fetchone()[0]
  if live>=AGENT_KEYS_MAX: raise ValueError(f'A computer holds keys for at most {AGENT_KEYS_MAX} agents')
  c.execute('DELETE FROM agent_keys WHERE parent=? AND agent=? AND revoked IS NULL',(device_id,name))
  token='aih_'+secrets.token_urlsafe(40); kid=AGENT_KEY_PREFIX+secrets.token_hex(8)
  c.execute('INSERT INTO agent_keys(id,parent,agent,hash,created) VALUES(?,?,?,?,?)',(kid,device_id,name,_ak_hash(token),time.time()))
 return dict(id=kid,agent=name,token=token,computer=p['label'])
def agent_keys_mine(device_id):
 """Device: this computer's agent keys (no secrets): which agents have one, which the owner revoked."""
 with connect() as c: return [_row(r) for r in c.execute('SELECT * FROM agent_keys WHERE parent=? ORDER BY agent',(device_id,))]

# ---- the portal ------------------------------------------------------------------------------------------------------------------------------
def _row(r): return dict(id=r['id'],key=r['parent'],agent=r['agent'],created=r['created'],last_seen=r['last_seen'],revoked=r['revoked'],revoked_by=r['revoked_by'] or '',state='revoked' if r['revoked'] else 'active')
def agent_keys_list(key: str=''):
 """Admin: every agent key (or one computer key's), newest first, with the computer key's name. No secrets."""
 if not isinstance(key,str): raise ValueError('key must be a key id')
 with connect() as c:
  rows=c.execute('SELECT a.*,t.label FROM agent_keys a JOIN tokens t ON t.id=a.parent WHERE ?=\'\' OR a.parent=? ORDER BY t.label,a.agent',(key,key)).fetchall()
 return [dict(_row(r),label=r['label']) for r in rows]
def agent_key_revoke(id: str,_actor=None):
 """Admin: revoke one agent's key on one computer. The agent is turned away at once, and stays blocked there (its computer cannot issue it a
 new key) until Allow again. The computer and its other agents are untouched."""
 if not isinstance(id,str) or not id.startswith(AGENT_KEY_PREFIX): raise ValueError('Name an agent key')
 from hubstore.admins import admin_name   # admins loads later than this module's callers need
 by=admin_name(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT parent,agent,revoked FROM agent_keys WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('Unknown agent key')
  if not r['revoked']: c.execute("UPDATE agent_keys SET revoked=?,revoked_by=?,hash='revoked:'||id WHERE id=?",(time.time(),str(by)[:120],id))
 return dict(revoked=True,id=id,agent=r['agent'],key=r['parent'])
def agent_key_allow(id: str):
 """Admin: lift the block a revoke left, so the computer may issue that agent a new key (its client does at its next start or enroll)."""
 if not isinstance(id,str) or not id.startswith(AGENT_KEY_PREFIX): raise ValueError('Name an agent key')
 with connect() as c:
  r=c.execute('SELECT parent,agent FROM agent_keys WHERE id=? AND revoked IS NOT NULL',(id,)).fetchone()
  if not r: raise ValueError('That agent key is not revoked')
  c.execute('DELETE FROM agent_keys WHERE id=?',(id,))
 return dict(allowed=True,agent=r['agent'],key=r['parent'])

# ---- the computer's key changing ------------------------------------------------------------------------------------------------------------
def _agent_keys_drop(c,key):
 """tokens.tokens_revoke_in: the computer's key is gone, so are its agents' keys (and their blocks)."""
 c.execute('DELETE FROM agent_keys WHERE parent=?',(key,))
def _agent_keys_move(c,old,new):
 """key_hygiene._retire_in: the computer's replaced key retires; its agents' keys (and blocks) now hang under the new key."""
 c.execute('UPDATE agent_keys SET parent=? WHERE parent=?',(new,old))
