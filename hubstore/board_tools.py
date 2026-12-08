"""Tools for board work, approved per project (hub 1.87.0; docs/agent-board.md, docs/pending/board-tools-1.87.0.md).

When the leader breaks an item into tasks it also says which tools the work needs: commands (python3, uv, npm, pytest ...), MCP servers, and
network hosts or credentials, each with a one-line reason. Tools the item's project has not been given yet make the item wait, before any of
its tasks is handed out, in the state "Needs your OK on tools": the approvals inbox (kind tools) and the item on the board show the list, and
a person who may decide approves, edits or declines it there. An approved list is kept per project (project_tools), so a later item that needs
nothing new does not ask again; one that needs a new tool asks for that one. A task added as one ready task may name its tools too (board_add
tools). The board setting ask_tools (on by default) turns the asking off: then nothing waits, and tools nobody approved are simply not given.

Deciding is the approvals inbox's: approval_approve (a fresh sign-in, audited), or on a multi-user hub whose approvals_by is maintainers, a
project's maintainer on their own page (/me), never for an item they added. Edit (board_tools_edit, portal only, audited) changes the list
before the yes. Decline: the item's tasks go ahead without the new tools, and the agent is told which tools were not approved, so it does
the work without them or says it could not; cancel the item to stop it altogether. An approved tool can be taken off a project again
(project_tools_remove). project_tools_get (portal, any key that may read the project, and the MCP tool of the same name) lists what a project
has, with what each kind of agent does with it.

What the list changes on a computer (never a full bypass): the AI Hub client (aihub-1.36.0 or newer) writes the approved commands and MCP
servers as Claude Code allow rules into the board task's own folder (.claude/settings.local.json: Bash(<command>:*), mcp__<server>), the same
narrow rules the Agent Kit writes (install_kit.py --allow-commands). Shells and programs that run anything at all are refused by name, and so
are wildcards. Codex, OpenCode and other agents are not narrowed per project (project_tools_get says how each one runs board work); network
hosts and credentials are listed for the agent and the person approving, and the hub never opens a host or hands out a secret. The hub's own
MCP server (ai-workspace) is always there and never asks. New tables only: project_tools, board_tools."""
import json, re, time
from hubstore.approvals import _gone, approvals_decider, approvals_mine_source, approvals_source
from hubstore.db import connect
from hubstore.formats import _cut
from hubstore.lookups import _multi_user

TOOL_KINDS=('command','mcp','network','credential')
KIND_WORDS=dict(command='command',mcp='MCP server',network='network host',credential='credential')
BUILTIN_MCP=frozenset({'ai-workspace'})   # the hub's own MCP server: every agent the Agent Kit set up has it
# Programs that would amount to running anything at all: never approved by name (the Agent Kit's list, builtin/agent-kit/install_kit.py).
SHELLS=frozenset({'bash','sh','zsh','fish','dash','ksh','csh','tcsh','pwsh','powershell','cmd','env','sudo','doas','su','xargs','nohup','eval',
 'exec','busybox','wsl','nice','timeout','time','watch','script','expect','runas'})
# Programs that can run other code: allowed when approved, but the approval view says so.
BROAD=frozenset({'python','python3','py','node','deno','bun','npx','npm','pnpm','yarn','uv','uvx','pip','pip3','pipx','perl','ruby','php','lua',
 'java','go','cargo','make','docker','podman','kubectl','ssh','git'})
NAME_RE=dict(command=re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,63}'),mcp=re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}'),
 network=re.compile(r'(?=.{1,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*(:[0-9]{1,5})?'),
 credential=re.compile(r'[A-Z_][A-Z0-9_]{0,63}'))
NAME_HINT=dict(command='a program name such as python3 or pytest (no path, spaces or wildcards)',mcp='an MCP server name such as github',
 network='a host such as pypi.org (no scheme, path or wildcard)',credential='the name of an environment variable such as GITHUB_TOKEN (never its value)')
TOOLS_MAX=25; REASON_MAX=200
STATES=('needs_ok','approved','declined','nothing_new','not_asked')
WAIT='Waits for your OK on the tools it needs (Approvals, or the item on the board)'
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS project_tools(project TEXT NOT NULL,kind TEXT NOT NULL,name TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',
  approved_by TEXT NOT NULL DEFAULT '',approved REAL NOT NULL,PRIMARY KEY(project,kind,name));
 CREATE TABLE IF NOT EXISTS board_tools(task TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',tools TEXT NOT NULL DEFAULT '[]',state TEXT NOT NULL,
  asked_by TEXT NOT NULL DEFAULT '',at REAL NOT NULL,decided_by TEXT NOT NULL DEFAULT '',decided REAL);
 CREATE INDEX IF NOT EXISTS board_tools_state ON board_tools(state,project);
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

# ---- what the board calls ----
def tools_record(c,t,tools,asked_by,now,ask=True):
 """Record the tools an item (or a ready task) asked for, inside the board's transaction, and return its state: needs_ok when it asks for a
 tool its project does not have and asking is on (its tasks wait), nothing_new, not_asked (asking is off), or '' when it named none."""
 from hubstore.board import _event
 if not tools:
  c.execute('DELETE FROM board_tools WHERE task=?',(t['id'],)); return ''
 marked=_mark(c,t['project'],tools); new=[x for x in marked if x['new']]
 state='needs_ok' if new and ask else 'not_asked' if new else 'nothing_new'
 c.execute('INSERT OR REPLACE INTO board_tools(task,project,tools,state,asked_by,at,decided_by,decided) VALUES(?,?,?,?,?,?,?,?)',
  (t['id'],t['project'] or '',json.dumps(marked),state,_cut(asked_by,120),now,'',None))
 names=', '.join(x['name'] for x in new)
 if state=='needs_ok':
  _event(c,t['id'],f'Needs your OK on tools: {_cut(names,200)}',now)
  from hubstore.notify_send import notify_event
  try:
   from hubstore.notify_events import _nt_deciders
   people=_nt_deciders(c,'approvals',t['project'],(t['created_by'],)) if t['project'] else set()
  except Exception: people=set()
  notify_event('approvals',f"Board work needs your OK on tools: {_pname(c,t['project'])}",f"{t['title']}: {_cut(names,200)}. Open Settings, Approvals in the hub to approve, edit or decline it.",people=people)
 elif state=='not_asked': _event(c,t['id'],f'Asked for tools this project does not have ({_cut(names,200)}); asking is off, so it goes ahead without them',now)
 else: _event(c,t['id'],'Needs only tools this project already has',now)
 return state
def tools_wait(c,t):
 """Whether a task waits for a yes to its own tools or its item's."""
 ids=[x for x in (t['id'],t['product']) if x]
 return bool(c.execute(f"SELECT 1 FROM board_tools WHERE state='needs_ok' AND task IN ({','.join('?'*len(ids))}) LIMIT 1",ids).fetchone())
def tools_view(c,id,full=False):
 """What a board task or item asked for: state, the tools (each marked new or not, and broad), who asked and decided. None when it named none."""
 r=c.execute('SELECT * FROM board_tools WHERE task=?',(id,)).fetchone()
 if not r: return None
 tools=json.loads(r['tools'] or '[]')
 v=dict(state=r['state'],count=len(tools),new=sum(1 for x in tools if x.get('new')),asked_by=r['asked_by'],at=r['at'],decided_by=r['decided_by'],decided=r['decided'])
 if full: v.update(tools=tools,harness=HARNESS)
 return v
def tools_prompt_line(c,t,product=None):
 """The tools part of a work prompt: what the project has, and what was asked for and not approved."""
 have=list(_approved(c,t['project']).values())
 lines=[]
 if have: lines.append('Tools approved for this work: '+', '.join(f"{x['name']} ({KIND_WORDS[x['kind']]})" for x in have)+'.')
 for id in (t['id'],product['id'] if product else ''):
  r=c.execute("SELECT tools,state FROM board_tools WHERE task=? AND state IN ('declined','not_asked')",(id,)).fetchone() if id else None
  if not r: continue
  missing=[x for x in json.loads(r['tools'] or '[]') if x.get('new') and (x['kind'],x['name']) not in {(h['kind'],h['name']) for h in have}]
  if missing: lines.append('These tools were not approved: '+', '.join(x['name'] for x in missing)+'. Do the work without them, or say in your answer that you could not.')
  break
 return ('\n'+'\n'.join(lines)+'\n') if lines else ''

# ---- what each kind of agent does with the list ----
HARNESS=[dict(agent='claude',name='Claude Code',applies=['command','mcp'],
  note='Applied: the AI Hub client (aihub-1.36.0 or newer) writes each approved command as Bash(<command>:*) and each MCP server as mcp__<server> '
  "to .claude/settings.local.json in the task's own folder, so the unattended run may use them and nothing else new."),
 dict(agent='codex',name='Codex',applies=[],
  note='Not narrowed per project: Codex runs board work in its workspace-write sandbox (commands inside the task folder, no network). The list '
  'goes to the agent with the task.'),
 dict(agent='opencode',name='OpenCode',applies=[],
  note='Not narrowed: board work runs with opencode run --auto, which already allows every tool. Approve with that in mind, or keep OpenCode '
  "off this project's board work (Board, Sub agents)."),
 dict(agent='other',name='Antigravity, Gemini CLI and other agents',applies=[],
  note="Not narrowed per project: the list goes to the agent with the task, and that agent's own settings decide."),
 dict(agent='network',name='Network hosts and credentials',applies=[],
  note='Listed for the agent and for you: the hub opens no host and hands out no secret. A credential must already be set on the computer '
  'that runs the task, never on the hub.')]

# ---- the approvals inbox (kind tools) ----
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
 """A project's maintainer decides the tools of its board work, never for an item they added themselves."""
 from hubstore.users import _projects_of
 projects=_projects_of(c,person,'maintainer'); keys=set(keys or ())
 return [dict(i,created_by='') for i in _waiting(c) if i['project'] and i['project'] in projects and i['created_by'] not in keys]
def _decide(ref,decision,by,actor):
 """approve: the new tools join the project's list (and every other item there that now needs nothing new goes ahead); decline: its tasks
 go ahead without them."""
 from hubstore.board import BOARD_WAKE, _event
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute("SELECT * FROM board_tools WHERE task=? AND state='needs_ok'",(ref,)).fetchone()
  if not r: raise _gone()
  item=_approval(c,r); new=item['tools']
  if decision=='approved':
   for x in new:
    c.execute('INSERT OR REPLACE INTO project_tools(project,kind,name,reason,approved_by,approved) VALUES(?,?,?,?,?,?)',(r['project'],x['kind'],x['name'],x['reason'],_cut(by,120),now))
   c.execute("UPDATE board_tools SET state='approved',decided_by=?,decided=? WHERE task=?",(_cut(by,120),now,ref))
   _event(c,ref,f"Tools approved by {by}: {_cut(', '.join(x['name'] for x in new),200)}",now)
   have=_approved(c,r['project'])
   for o in c.execute("SELECT * FROM board_tools WHERE state='needs_ok' AND project=? AND task!=?",(r['project'],ref)).fetchall():
    if all((x['kind'],x['name']) in have for x in json.loads(o['tools'] or '[]')):
     c.execute("UPDATE board_tools SET state='approved',decided_by=?,decided=? WHERE task=?",(_cut(by,120),now,o['task']))
     _event(c,o['task'],f'Its tools were approved with another item by {by}',now)
  else:
   c.execute("UPDATE board_tools SET state='declined',decided_by=?,decided=? WHERE task=?",(_cut(by,120),now,ref))
   _event(c,ref,f'{by} declined the new tools: its tasks go ahead without them',now)
 BOARD_WAKE.set()
 return dict({k:v for k,v in item.items() if k not in ('harness','created_by')},done=dict(state='approved' if decision=='approved' else 'declined'))
approvals_source('tools',_items); approvals_decider('tools',_decide); approvals_mine_source('tools',_items_mine)

# ---- operations ----
def board_tools_edit(id: str,tools: list):
 """Admin (portal): change the tools a board item (or ready task) asks for while it waits for your OK: the whole list, each
 {kind command|mcp|network|credential, name, reason}. Tools its project already has never ask; when nothing new is left it goes ahead. Shells
 and wildcards are refused. Approving stays the approvals inbox's (approval_approve)."""
 from hubstore.board import BOARD_WAKE, _event, _row
 tools,_=_clean_tools(tools)
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_row(c,id)
  r=c.execute('SELECT * FROM board_tools WHERE task=?',(id,)).fetchone()
  if not r or r['state']!='needs_ok': raise ValueError('Only a list that waits for your OK can be changed: this one was decided already, or asks for nothing')
  marked=_mark(c,t['project'],tools); new=[x for x in marked if x['new']]
  state='needs_ok' if new else 'nothing_new'
  c.execute('UPDATE board_tools SET tools=?,state=?,decided_by=?,decided=? WHERE task=?',(json.dumps(marked),state,'' if new else 'You (portal)',None if new else now,id))
  _event(c,id,'Its tool list was changed by you'+('' if new else ': it needs nothing new now, so it goes ahead'),now)
  out=tools_view(c,id,True)
 BOARD_WAKE.set()
 return out
def _readable_project(c,device_id,project_id):
 if not device_id or device_id=='web': return
 from hubstore.access import _readable
 mine=_readable(c,device_id)
 if mine is not None and project_id not in mine: raise ValueError('Project not found')
def project_tools_get(device_id='web',project_id: str=''):
 """The tools a project's board work may use (approved in the approvals inbox), each with its reason and who approved it; what waits for an
 OK there; and what each kind of agent does with the list (harness: Claude Code gets them as allow rules in the task's folder; Codex,
 OpenCode and others are not narrowed per project). project_id "" is board work with no project. The hub's own MCP server (builtin) never
 needs an approval."""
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
 """Admin (portal): take one approved tool off a project's list. Board work handed out from now on no longer gets it; the next item that
 needs it asks again."""
 if kind not in TOOL_KINDS or not isinstance(name,str) or not isinstance(project_id,str): raise ValueError('Name the project, the kind and the tool')
 with connect() as c:
  if not c.execute('DELETE FROM project_tools WHERE project=? AND kind=? AND name=?',(project_id,kind,name)).rowcount: raise ValueError('That tool is not on the project\'s list')
 return project_tools_get('web',project_id)
