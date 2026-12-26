"""Tools for board work, kept per project (hub 1.87.0, changed in 1.98.0; docs/agent-board.md, docs/pending/board-folders-1.98.0.md).

When the leader breaks an item into tasks it also says which tools the work needs: commands (python3, uv, npm, pytest ...), MCP servers, and
network hosts or credentials, each with a one-line reason. Since hub 1.98.0 nothing waits for an OK on them: the tools the leader names are
added to the project's list at once (project_tools, approved_by "The leader"), and its tasks go out. What a person now allows one by one is a
folder outside a task's own folder (hubstore/board_folders.py, approvals kind folder). The list is kept per project, so a later item that needs
nothing new adds nothing; one that names a new tool adds that one. A task added as one ready task may name its tools too (board_add tools).

"Use tools" (the board setting use_tools, on by default, and the same choice on each item or task: board_add / board_task_set use_tools)
turns this off: then the leader's tools are not added, and the work gets no tools beyond its own folder and the hub's own MCP server; the
client leaves the project's commands and MCP servers out of the task's allow rules. The older setting ask_tools (1.87.0) is still accepted and
does nothing. Lists that waited for an OK under 1.87.0 are granted when the hub starts, so nothing stays stuck.

An added tool can be taken off a project again (project_tools_remove). project_tools_get (portal, any key that may read the project, and the
MCP tool of the same name) lists what a project has, with what each kind of agent does with it.

What the list changes on a computer (never a full bypass): the AI Hub client (aihub-1.36.0 or newer) writes the project's commands and MCP
servers as Claude Code allow rules into the board task's own folder (.claude/settings.local.json: Bash(<command>:*), mcp__<server>), the same
narrow rules the Agent Kit writes (install_kit.py --allow-commands). Shells and programs that run anything at all are refused by name, and so
are wildcards. Codex, OpenCode and other agents are not narrowed per project (project_tools_get says how each one runs board work); network
hosts and credentials are listed for the agent, and the hub never opens a host or hands out a secret. The hub's own MCP server (ai-workspace)
is always there. Tables: project_tools, board_tools, board_tools_use (1.98.0), project_tools_off (1.323.0: what a person took off a project's list, which the hub
never adds by itself). Hub 1.323.0: work that named no tools gets the ordinary programs its words and the project's files show (hubstore/board_tools_found.py)."""
import json, re, time
from hubstore.approvals import _gone, approvals_decider, approvals_mine_source, approvals_source
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _multi_user

TOOL_KINDS=('command','mcp','network','credential')
KIND_WORDS=dict(command='command',mcp='MCP server',network='network host',credential='credential')
BUILTIN_MCP=frozenset({'ai-workspace'})   # the hub's own MCP server: every agent the Agent Kit set up has it
# Programs that would amount to running anything at all: never added by name (the Agent Kit's list, builtin/agent-kit/install_kit.py).
SHELLS=frozenset({'bash','sh','zsh','fish','dash','ksh','csh','tcsh','pwsh','powershell','cmd','env','sudo','doas','su','xargs','nohup','eval',
 'exec','busybox','wsl','nice','timeout','time','watch','script','expect','runas'})
# Programs that can run other code: added when named, but the list says so.
BROAD=frozenset({'python','python3','py','node','deno','bun','npx','npm','pnpm','yarn','uv','uvx','pip','pip3','pipx','perl','ruby','php','lua',
 'java','go','cargo','make','docker','podman','kubectl','ssh','git'})
NAME_RE=dict(command=re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,63}'),mcp=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}'),
 network=re.compile(r'(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*(:[0-9]{1,5})?'),
 credential=re.compile(r'[A-Z_][A-Z0-9_]{0,63}'))
NAME_HINT=dict(command='a program name such as python3 or pytest (no path, spaces or wildcards)',mcp='an MCP server name such as github',
 network='a host such as pypi.org (no scheme, path or wildcard)',credential='the name of an environment variable such as GITHUB_TOKEN (never its value)')
TOOLS_MAX=25; REASON_MAX=200
STATES=('needs_ok','approved','declined','nothing_new','not_asked','not_used')   # needs_ok, declined, not_asked: only before 1.98.0
GRANTED_BY='The leader (added at once since hub 1.98.0)'
WAIT='Waits for your OK on the tools it needs (Approvals, or the item on the board)'   # 1.87.0 wording; nothing waits on tools since 1.98.0
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS project_tools(project TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',
  approved_by TEXT NOT NULL DEFAULT '',approved REAL NOT NULL,PRIMARY KEY(project,kind,name));
 CREATE TABLE IF NOT EXISTS board_tools(task TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',tools TEXT NOT NULL DEFAULT '[]',state TEXT NOT NULL,
  asked_by TEXT NOT NULL DEFAULT '',at REAL NOT NULL,decided_by TEXT NOT NULL DEFAULT '',decided REAL);
 CREATE INDEX IF NOT EXISTS board_tools_state ON board_tools(state,project);
 CREATE TABLE IF NOT EXISTS board_tools_use(task TEXT PRIMARY KEY,use INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS project_tools_off(project TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(project,kind,name));
 ''')

# ---- the list ----
def _clean_tool(x):
 """One tool, checked and in its usual form: {kind, name, reason}; ValueError with why when it is not one. None for the hub's own server."""
 if not isinstance(x,dict): raise ValueError('each tool is {"kind": ..., "name": ..., "reason": ...}')
 kind=x.get('kind'); name=x.get('name'); reason=x.get('reason',x.get('why',''))
 if kind not in TOOL_KINDS: raise ValueError('a tool\'s kind is one of: '+', '.join(TOOL_KINDS))
 if not isinstance(name,str) or not name.strip(): raise ValueError(f'name the {KIND_WORDS[kind]}')
 name=name.strip()
 if kind=='network': name=name.lower().removeprefix('https://').removeprefix('http://').rstrip('/')
 if kind=='credential': name=name.upper()
 if kind=='command': name=name.removesuffix('.exe')
 if '*' in name or not NAME_RE[kind].fullmatch(name): raise ValueError(f'"{_cut(name,60)}" is not {NAME_HINT[kind]}')
 if kind=='command' and name.lower() in SHELLS: raise ValueError(f'"{name}" would let the agent run anything at all, so the board never allows it')
 if kind=='mcp' and name in BUILTIN_MCP: return None
 if not isinstance(reason,str): reason=''
 return dict(kind=kind,name=name,reason=_cut(' '.join(reason.split()),REASON_MAX))
def _clean_tools(tools,strict=True):
 """A tool list, checked, without repeats or the hub's own server. strict: ValueError on the first bad tool (a person or an agent asked);
 otherwise bad ones are left out (a leader's answer) and their reasons returned. Returns (tools, dropped)."""
 if tools is None: return [],[]
 if not isinstance(tools,list): raise ValueError('tools is a list of {"kind": ..., "name": ..., "reason": ...}')
 out=[]; seen=set(); dropped=[]
 for x in tools:
  try: t=_clean_tool(x)
  except ValueError as e:
   if strict: raise
   dropped.append(str(e)); continue
  if t is None or (t['kind'],t['name']) in seen: continue
  seen.add((t['kind'],t['name'])); out.append(t)
 if len(out)>TOOLS_MAX:
  if strict: raise ValueError(f'at most {TOOLS_MAX} tools')
  dropped.append(f'more than {TOOLS_MAX} tools: the rest were left out'); out=out[:TOOLS_MAX]
 return out,dropped
def tools_from_answer(d):
 """The tools in a leader's parsed answer ({"tasks": [...], "tools": [...]}), the bad ones left out: (tools, dropped)."""
 tools=d.get('tools') if isinstance(d,dict) else None
 if not isinstance(tools,list): return [],[]
 return _clean_tools(tools,strict=False)
def _approved(c,project):
 return {(r['kind'],r['name']):dict(r) for r in c.execute('SELECT * FROM project_tools WHERE project=? ORDER BY kind,name',(project or '',))}
def _broad(t): return t['kind']=='command' and t['name'].lower() in BROAD
def _mark(c,project,tools):
 have=_approved(c,project)
 return [dict(t,new=(t['kind'],t['name']) not in have,broad=_broad(t)) for t in tools]
def _tools_grant(c,project,tools,by,now):
 for x in tools:
  c.execute('INSERT OR IGNORE INTO project_tools(project,kind,name,reason,approved_by,approved) VALUES(?,?,?,?,?,?)',
   (project or '',x['kind'],x['name'],x.get('reason',''),_cut(by,120),now))

# ---- Use tools (1.98.0) ----
def tools_use(c,t,s=None):
 """Whether board work gets tools: the task's own choice, else its item's, else the board setting use_tools (on by default)."""
 for id in (t['id'],t['product'] if 'product' in t.keys() else ''):
  if not id: continue
  r=c.execute('SELECT use FROM board_tools_use WHERE task=?',(id,)).fetchone()
  if r: return bool(r[0])
 if s is None:
  from hubstore.board import _settings
  s=_settings(c)
 return s.get('use_tools',True) is not False
def tools_set_use(c,id,use):
 """Set Use tools on one item or task (inside the board's transaction)."""
 if not isinstance(use,bool): raise ValueError('use_tools must be true or false')
 c.execute('INSERT OR REPLACE INTO board_tools_use(task,use) VALUES(?,?)',(id,1 if use else 0))

# ---- what the board calls ----
def tools_record(c,t,tools,asked_by,now,ask=None,granted=GRANTED_BY):
 """Record the tools an item (or a ready task) named, inside the board's transaction, and return its state: approved (new tools were added to
 the project's list at once), not_used (Use tools is off for it, so nothing was added), nothing_new, or '' when it named none. ask is the
 1.87.0 setting and is ignored. granted (1.323.0): who the new ones are written down under."""
 from hubstore.board import _event
 if not tools:
  c.execute('DELETE FROM board_tools WHERE task=?',(t['id'],)); return ''
 marked=_mark(c,t['project'],tools); new=[x for x in marked if x['new']]
 use=tools_use(c,t)
 state='approved' if new and use else 'not_used' if new else 'nothing_new'
 c.execute('INSERT OR REPLACE INTO board_tools(task,project,tools,state,asked_by,at,decided_by,decided) VALUES(?,?,?,?,?,?,?,?)',
  (t['id'],t['project'] or '',json.dumps(marked),state,_cut(asked_by,120),now,granted if state=='approved' else '',now if state=='approved' else None))
 names=', '.join(x['name'] for x in new)
 if state=='approved':
  _tools_grant(c,t['project'],new,granted,now)
  _event(c,t['id'],f'Tools added to the project for its agents: {_cut(names,200)}'+('' if granted==GRANTED_BY else ' (nobody named any: the hub took them from its files and the task)'),now)
 elif state=='not_used': _event(c,t['id'],f'Named tools this project does not have ({_cut(names,200)}); Use tools is off, so none were added',now)
 else: _event(c,t['id'],'Needs only tools this project already has',now)
 return state
def tools_wait(c,t):
 """Since 1.98.0 nothing waits for an OK on tools."""
 return False
def tools_view(c,id,full=False):
 """What a board task or item named: state, the tools (each marked new or not, and broad), who named and added them. None when it named none."""
 r=c.execute('SELECT * FROM board_tools WHERE task=?',(id,)).fetchone()
 if not r: return None
 tools=json.loads(r['tools'] or '[]')
 v=dict(state=r['state'],count=len(tools),new=sum(1 for x in tools if x.get('new')),asked_by=r['asked_by'],at=r['at'],decided_by=r['decided_by'],decided=r['decided'])
 if full: v.update(tools=tools,harness=HARNESS)
 return v
def tools_prompt_line(c,t,product=None):
 """The tools part of a work prompt: what the project has, or that Use tools is off."""
 if not tools_use(c,t):
  return '\nUse tools is off for this work: you get no tools beyond your task folder and the hub\'s own MCP server. Do the work without them, or say in your answer what you could not do.\n'
 have=list(_approved(c,t['project']).values())
 lines=[]
 if have: lines.append('Tools for this work: '+', '.join(f"{x['name']} ({KIND_WORDS[x['kind']]})" for x in have)+'.')
 for id in (t['id'],product['id'] if product else ''):
  r=c.execute("SELECT tools,state FROM board_tools WHERE task=? AND state IN ('declined','not_asked','not_used')",(id,)).fetchone() if id else None
  if not r: continue
  missing=[x for x in json.loads(r['tools'] or '[]') if x.get('new') and (x['kind'],x['name']) not in {(h['kind'],h['name']) for h in have}]
  if missing: lines.append('These tools were not given: '+', '.join(x['name'] for x in missing)+'. Do the work without them, or say in your answer that you could not.')
  break
 return ('\n'+'\n'.join(lines)+'\n') if lines else ''

# ---- what each kind of agent does with the list ----
HARNESS=[dict(agent='claude',name='Claude Code',applies=['command','mcp'],
  note='Applied: the AI Hub client (aihub-1.36.0 or newer) writes each command as Bash(<command>:*) and each MCP server as mcp__<server> '
  "to .claude/settings.local.json in the task's own folder, so the unattended run may use them and nothing else new. With Use tools off "
  '(client aihub-1.38.0 or newer) it writes only the hub\'s own server.'),
 dict(agent='codex',name='Codex',applies=[],
  note='Not narrowed per project: Codex runs board work in its workspace-write sandbox (commands inside the task folder, no network). The list '
  'goes to the agent with the task.'),
 dict(agent='opencode',name='OpenCode',applies=[],
  note='Not narrowed: board work runs with opencode run --auto, which already allows every tool. Keep that in mind, or keep OpenCode '
  "off this project's board work (Board, Sub agents)."),
 dict(agent='other',name='Antigravity, Gemini CLI and other agents',applies=[],
  note="Not narrowed per project: the list goes to the agent with the task, and that agent's own settings decide."),
 dict(agent='network',name='Network hosts and credentials',applies=[],
  note='Listed for the agent and for you: the hub opens no host and hands out no secret. A credential must already be set on the computer '
  'that runs the task, never on the hub.')]

# ---- the approvals inbox (kind tools): only lists left from before 1.98.0 ----
def _pname(c,project):
 if not project: return 'No project'
 r=c.execute('SELECT name FROM projects WHERE id=?',(project,)).fetchone()
 return r[0] if r else project
def _approval(c,r):
 tools=json.loads(r['tools'] or '[]'); new=[x for x in tools if x.get('new')]
 b=c.execute('SELECT title,created_by FROM board_tasks WHERE id=?',(r['task'],)).fetchone()
 title=b['title'] if b else r['task']; pname=_pname(c,r['project'])
 what=f"let board work in {pname} use {len(new)} new tool{'s' if len(new)!=1 else ''}: "+', '.join(x['name'] for x in new)
 return dict(id='tools:'+r['task'],kind='tools',project=r['project'],project_name=pname,what=_cut(what,300),asked_by=_cut(f"{r['asked_by']} for “{title}”",120),
  at=r['at'],board_id=r['task'],title=title,tools=new,already=[x for x in tools if not x.get('new')],harness=HARNESS,
  created_by=b['created_by'] if b else '',decide=['approve','decline'])
def _waiting(c): return [_approval(c,r) for r in c.execute("SELECT * FROM board_tools WHERE state='needs_ok' AND task IN (SELECT id FROM board_tasks "
 "WHERE status NOT IN ('done','cancelled')) ORDER BY at").fetchall()]
def _items():
 with connect() as c: return _waiting(c)
def _items_mine(c,person,keys):
 from hubstore.users import _projects_of
 projects=_projects_of(c,person,'maintainer'); keys=set(keys or ())
 return [dict(i,created_by='') for i in _waiting(c) if i['project'] and i['project'] in projects and i['created_by'] not in keys]
def _decide(ref,decision,by,actor):
 """approve: the new tools join the project's list; decline: its tasks go ahead without them. Only a list left from before 1.98.0 can wait."""
 from hubstore.board import BOARD_WAKE, _event
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute("SELECT * FROM board_tools WHERE task=? AND state='needs_ok'",(ref,)).fetchone()
  if not r: raise _gone()
  item=_approval(c,r); new=item['tools']
  if decision=='approved':
   _tools_grant(c,r['project'],new,by,now)
   c.execute("UPDATE board_tools SET state='approved',decided_by=?,decided=? WHERE task=?",(_cut(by,120),now,ref))
   _event(c,ref,f"Tools approved by {by}: {_cut(', '.join(x['name'] for x in new),200)}",now)
  else:
   c.execute("UPDATE board_tools SET state='declined',decided_by=?,decided=? WHERE task=?",(_cut(by,120),now,ref))
   _event(c,ref,f'{by} declined the new tools: its tasks go ahead without them',now)
 BOARD_WAKE.set()
 return dict({k:v for k,v in item.items() if k not in ('harness','created_by')},done=dict(state='approved' if decision=='approved' else 'declined'))
approvals_source('tools',_items); approvals_decider('tools',_decide); approvals_mine_source('tools',_items_mine)

def tools_grant_waiting():
 """1.98.0: lists that waited for an OK under 1.87.0 are granted, so no item stays stuck behind the old gate. Runs when the hub starts."""
 now=time.time(); n=0
 with connect() as c:
  for r in c.execute("SELECT * FROM board_tools WHERE state='needs_ok'").fetchall():
   new=[x for x in json.loads(r['tools'] or '[]') if x.get('new')]
   _tools_grant(c,r['project'],new,GRANTED_BY,now)
   c.execute("UPDATE board_tools SET state='approved',decided_by=?,decided=? WHERE task=?",(GRANTED_BY,now,r['task']))
   n+=1
 return n
try: tools_grant_waiting()
except Exception: pass

# ---- operations ----
def board_tools_edit(id: str,tools: list):
 """Admin (portal): change the tools a board item (or ready task) names while it is not finished: the whole list, each
 {kind command|mcp|network|credential, name, reason}. New ones are added to its project's list unless Use tools is off for it. Shells and
 wildcards are refused. To take a tool off the project again use project_tools_remove."""
 from hubstore.board import BOARD_WAKE, _event, _row
 tools,_=_clean_tools(tools)
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_row(c,id)
  if t['status'] in ('done','cancelled'): raise ValueError('This one is finished: its tool list can no longer change')
  tools_record(c,t,tools,'You (portal)',now)
  for x in tools: c.execute('DELETE FROM project_tools_off WHERE project=? AND kind=? AND name=?',(t['project'] or '',x['kind'],x['name']))   # 1.323.0: a person wants it again
  _event(c,id,'Its tool list was changed by you',now)
  out=tools_view(c,id,True)
 BOARD_WAKE.set()
 return out
def _readable_project(c,device_id,project_id):
 if not device_id or device_id=='web': return
 from hubstore.access import _readable
 mine=_readable(c,device_id)
 if mine is not None and project_id not in mine: raise ValueError('Project not found')
def project_tools_get(device_id='web',project_id: str=''):
 """The tools a project's board work may use (added by its leaders, or approved before hub 1.98.0), each with its reason and who added it;
 and what each kind of agent does with the list (harness: Claude Code gets them as allow rules in the task's folder; Codex, OpenCode and
 others are not narrowed per project). project_id "" is board work with no project. The hub's own MCP server (builtin) is always there."""
 if not isinstance(project_id,str): raise ValueError('project_id must be text')
 with connect() as c:
  if project_id and not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('Project not found')
  _readable_project(c,device_id,project_id)
  tools=[dict(kind=r['kind'],name=r['name'],reason=r['reason'],approved_by=r['approved_by'],approved=r['approved'],broad=_broad(r))
   for r in _approved(c,project_id).values()]
  waiting=c.execute("SELECT count(*) FROM board_tools WHERE state='needs_ok' AND project=?",(project_id,)).fetchone()[0]
  return dict(project=project_id,project_name=_pname(c,project_id),tools=tools,waiting=waiting,builtin=sorted(BUILTIN_MCP),harness=HARNESS,
   kinds=list(TOOL_KINDS),multi=_multi_user(c))
def project_tools_remove(project_id: str,kind: str,name: str):
 """Admin (portal): take one tool off a project's list. Board work handed out from now on no longer gets it; the next item whose leader
 names it adds it again (unless Use tools is off); the hub never does by itself (hub 1.323.0)."""
 if kind not in TOOL_KINDS or not isinstance(name,str) or not isinstance(project_id,str): raise ValueError('Name the project, the kind and the tool')
 with connect() as c:
  if not c.execute('DELETE FROM project_tools WHERE project=? AND kind=? AND name=?',(project_id,kind,name)).rowcount: raise ValueError('That tool is not on the project\'s list')
  c.execute('INSERT OR REPLACE INTO project_tools_off(project,kind,name,at) VALUES(?,?,?,?)',(project_id,kind,name,time.time()))   # 1.323.0
 return project_tools_get('web',project_id)
