"""Folders outside a board task's own folder, allowed one by one by a person (hub 1.98.0; docs/agent-board.md,
docs/pending/board-folders-1.98.0.md).

A board task runs on a computer inside its own folder (~/.config/ai-hub/tasks/<id>/), and an unattended agent may not touch anything outside
it. Some work has to, such as publishing a website into a web root. Since hub 1.98.0 such a task asks first, and a person allows or declines:

- The leader may name folders per task when it breaks an item down ({"folders": [{"path", "access": "read"|"write", "reason"}]} on a task in
  its answer). That task waits, before it is handed out, until each folder is decided.
- A worker that finds it needs one ends its answer with a line per folder:  NEED FOLDER: /absolute/path | read or write | why. The task then
  goes back to To do and waits; once each folder is decided, it is handed out again with its earlier answer and is told what it may use.
- Deciding: the approvals inbox (kind folder: Approve or Decline, a fresh sign-in, audited), the task's pop-up on the board (the same two
  buttons), or on a multi-user hub whose approvals_by is maintainers, a project's maintainer on their own page, never for a task they added.
  board_folder_allow (portal only) allows a folder on a task or an item before anyone asks; on an item it counts for all its tasks.
  board_folder_remove takes one off again. A folder declined once is not asked about again for that task: the worker is told to do without.
- What it changes on a computer: the AI Hub client (aihub-1.38.0 or newer) asks board_task_access (with its own key, only for a board task it
  has claimed) and writes Claude Code rules into the task's folder (.claude/settings.local.json): read gives Read(//path/**), so the agent
  may read and search there with its file tools; write also gives Edit(//path/**) and adds the folder to additionalDirectories, so it may
  change files and run its commands there. A reviewer or a breakdown only ever gets read. The client checks each folder again itself and
  refuses the root, a home folder as a whole, a folder that holds this computer's keys and the hub's own settings. Codex, OpenCode and
  other agents get no extra folders: their tasks are told so.
- Refused on the hub already: a path that is not absolute, the root or a whole drive, system folders (/etc, /usr, C:/Windows ...), /home,
  /Users, /var, /opt, /mnt, /media, /srv, /tmp themselves, a whole home folder (/home/pat, C:/Users/pat), and any folder that holds keys
  (.ssh, .gnupg, .aws, .azure, .kube, .docker, .password-store, .claude, .codex, AppData, the hub client's .config/ai-hub).
New table only: board_folders."""
import re, secrets, time
from hubstore.approvals import _gone, approvals_decider, approvals_mine_source, approvals_source
from hubstore.db import connect
from hubstore.formats import _cut

FOLDER_ACCESS=('read','write')
FOLDER_STATES=('needs_ok','allowed','declined')
FOLDER_WAIT='Waits for your OK on a folder outside its own (Approvals, or the task on the board)'
FOLDER_CARRY_ON=('You asked to use folders outside your task folder, and the owner has decided: the folders part of this prompt says which you '
 'may use now and which were not allowed. Carry on with the work from where your earlier answer stopped.')
FOLDERS_MAX=10; FOLDER_PATH_MAX=400; FOLDER_REASON_MAX=200
FOLDER_SYSTEM=frozenset({'etc','root','boot','proc','sys','dev','bin','sbin','usr','lib','lib32','lib64','libx32','run','system','library',
 'private','cores'})
FOLDER_TOPS=frozenset({'home','users','var','opt','mnt','media','srv','tmp','volumes','data'})
FOLDER_WINDOWS=frozenset({'windows','program files','program files (x86)','programdata','$recycle.bin','system volume information',
 'recovery','boot','perflogs'})
FOLDER_GUARDED=frozenset({'.ssh','.gnupg','.aws','.azure','.kube','.docker','.password-store','.claude','.codex','appdata','keychains'})
FOLDER_HOW=('If the work must read or change files outside your task folder, do what you can, then end your answer with one line per folder: '
 'NEED FOLDER: /absolute/path | read or write | why. The owner decides, and the task comes back to you with the answer. Ask for the '
 'narrowest folder that will do; never a home folder as a whole, a system folder or a folder that holds keys.')
FOLDER_NEED_RE=re.compile(r'^[ \t>*_`#-]*NEED[ _-]FOLDER[ \t*_]*:[ \t*_]*(.+?)[ \t]*$',re.I|re.M)
FOLDER_DRIVE_RE=re.compile(r'([A-Za-z]):(/.*)?')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS board_folders(id TEXT PRIMARY KEY,task TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',path TEXT NOT NULL,
  access TEXT NOT NULL,reason TEXT NOT NULL DEFAULT '',state TEXT NOT NULL,asked_by TEXT NOT NULL DEFAULT '',at REAL NOT NULL,
  decided_by TEXT NOT NULL DEFAULT '',decided REAL);
 CREATE INDEX IF NOT EXISTS board_folders_task ON board_folders(task,state);
 CREATE INDEX IF NOT EXISTS board_folders_state ON board_folders(state);
 ''')

def _bf_g(t,k):
 try: return t[k] if k in t.keys() else ''
 except Exception: return ''

# ---- one folder ----
def _fold_clean(path):
 """A folder path, checked and in its usual form (/a/b, or D:/a/b on Windows); ValueError with why when it may not be asked for."""
 if not isinstance(path,str): raise ValueError('a folder is a path, such as /srv/www')
 p=path.strip().replace(chr(92),'/')
 if not p: raise ValueError('name the folder')
 if len(p)>FOLDER_PATH_MAX: raise ValueError(f'a folder path is at most {FOLDER_PATH_MAX} characters')
 if any(ord(ch)<32 or ch in '*?[]~$`"' for ch in p): raise ValueError(f'"{_cut(p,80)}" is not a plain folder path (no wildcards, ~ or $)')
 m=FOLDER_DRIVE_RE.fullmatch(p)
 if m: drive=m.group(1).upper()+':'; rest=m.group(2) or '/'
 elif p.startswith('/') and not p.startswith('//'): drive=''; rest=p
 else: raise ValueError(f'"{_cut(p,80)}" is not an absolute path, such as /srv/www or D:/Sites')
 parts=[x for x in rest.split('/') if x]
 if any(x in ('.','..') for x in parts): raise ValueError('a folder path may not use . or ..')
 if not parts: raise ValueError('not the root folder or a whole drive')
 low=[x.lower() for x in parts]
 if drive:
  if low[0] in FOLDER_WINDOWS: raise ValueError(f'{drive}/{parts[0]} is a system folder')
  if low[0]=='users' and len(parts)<3: raise ValueError('not a home folder as a whole: name a folder inside it')
 else:
  if low[0] in FOLDER_SYSTEM: raise ValueError(f'/{parts[0]} is a system folder')
  if len(parts)==1 and low[0] in FOLDER_TOPS: raise ValueError(f'/{parts[0]} as a whole is too wide: name a folder inside it')
  if low[0] in ('home','users') and len(parts)<3: raise ValueError('not a home folder as a whole: name a folder inside it')
 for i,x in enumerate(low):
  if x in FOLDER_GUARDED or (x=='.config' and i+1<len(low) and low[i+1]=='ai-hub'):
   raise ValueError(f'"{_cut(p,80)}" holds keys or the hub\'s own settings, so the board never allows it')
 return drive+'/'+'/'.join(parts)
def _fold_one(x):
 if isinstance(x,str): x=dict(path=x)
 if not isinstance(x,dict): raise ValueError('each folder is {"path": ..., "access": "read" or "write", "reason": ...}')
 access=x.get('access') or 'write'
 if access not in FOLDER_ACCESS: raise ValueError('a folder\'s access is read or write')
 reason=x.get('reason',x.get('why',''))
 if not isinstance(reason,str): reason=''
 return dict(path=_fold_clean(x.get('path')),access=access,reason=_cut(' '.join(reason.split()),FOLDER_REASON_MAX))
def _fold_list(folders,strict=True):
 """A folder list, checked, without repeats (write wins over read). strict: ValueError on the first bad one; otherwise bad ones are left out
 and their reasons returned. Returns (folders, dropped)."""
 if folders is None: return [],[]
 if not isinstance(folders,list): raise ValueError('folders is a list of {"path": ..., "access": ..., "reason": ...}')
 out={}; dropped=[]
 for x in folders:
  try: f=_fold_one(x)
  except ValueError as e:
   if strict: raise
   dropped.append(str(e)); continue
  k=_bf_key(f['path'])
  if k in out:
   if f['access']=='write': out[k]['access']='write'
   continue
  out[k]=f
 got=list(out.values())
 if len(got)>FOLDERS_MAX:
  if strict: raise ValueError(f'at most {FOLDERS_MAX} folders')
  dropped.append(f'more than {FOLDERS_MAX} folders: the rest were left out'); got=got[:FOLDERS_MAX]
 return got,dropped
def _bf_key(path): return path.lower() if FOLDER_DRIVE_RE.match(path) else path
def _fold_covers(have,path,access):
 """Whether a list of (path, access) already gives this folder (it or a folder above it, with the same or more access)."""
 k=_bf_key(path)
 for p,a in have:
  hk=_bf_key(p)
  if (k==hk or k.startswith(hk.rstrip('/')+'/')) and (access=='read' or a=='write'): return True
 return False

# ---- what the board calls ----
def _bf_ids(t): return [x for x in (_bf_g(t,'id'),_bf_g(t,'product')) if x]
def _bf_rows(c,t,states):
 ids=_bf_ids(t)
 if not ids: return []
 return sorted((r for x in dict.fromkeys(ids) for r in c.execute('SELECT * FROM board_folders WHERE task=? ORDER BY at',(x,)) if r['state'] in states),key=lambda r:r['at'])   # 1.275.0: one id at a time, so a list reads it in one set
def folders_record(c,t,folders,asked_by,now,notify=True):
 """Record folders a task asks for (already checked), inside the board's transaction. A folder it already has, or that waits already, is
 skipped; one declined before for it is dropped. Returns (new, dropped): the new requests (each waits for a person) and why others were not."""
 from hubstore.board import _event
 have=[(r['path'],r['access']) for r in _bf_rows(c,t,('allowed',))]
 waiting=[(r['path'],r['access']) for r in _bf_rows(c,t,('needs_ok',))]
 declined=[(r['path'],r['access']) for r in _bf_rows(c,t,('declined',))]
 count=len(have)+len(waiting); new=[]; dropped=[]
 for f in folders:
  if _fold_covers(have,f['path'],f['access']) or _fold_covers(waiting,f['path'],f['access']): continue
  if _fold_covers(declined,f['path'],f['access']): dropped.append(f"{f['path']}: declined before"); continue
  if count>=FOLDERS_MAX: dropped.append(f"{f['path']}: more than {FOLDERS_MAX} folders"); continue
  id='bf_'+secrets.token_hex(6); count+=1
  c.execute('INSERT INTO board_folders(id,task,project,path,access,reason,state,asked_by,at) VALUES(?,?,?,?,?,?,?,?,?)',
   (id,t['id'],_bf_g(t,'project') or '',f['path'],f['access'],f['reason'],'needs_ok',_cut(asked_by,120),now))
  new.append(dict(f,id=id))
 if new:
  names=', '.join(f"{f['path']} ({f['access']})" for f in new)
  _event(c,t['id'],f'Needs your OK on a folder outside its own: {_cut(names,200)}',now)
  if notify:
   try:
    from hubstore.notify_send import notify_event
    from hubstore.places import place_task
    try:
     from hubstore.notify_events import _nt_deciders
     people=_nt_deciders(c,'approvals',_bf_g(t,'project'),(_bf_g(t,'created_by'),)) if _bf_g(t,'project') else set()
    except Exception: people=set()
    notify_event('approvals',f"Board work asks to use a folder: {_bf_pname(c,_bf_g(t,'project'))}",
     f"{_bf_g(t,'title')}: {_cut(names,200)}. Open Settings, Approvals in the hub to allow or decline it.",people=people,open=place_task(t['id']))
   except Exception: pass
 return new,dropped
def folders_from_reply(text):
 """The folders a worker's answer asks for (NEED FOLDER: path | read or write | why lines), checked: (folders, dropped)."""
 if not isinstance(text,str): return [],[]
 asked=[]
 for m in FOLDER_NEED_RE.finditer(text):
  bits=[x.strip() for x in m.group(1).split('|')]
  access=(bits[1].lower() if len(bits)>1 else '') or 'write'
  if access not in FOLDER_ACCESS: access='write' if 'write' in access else 'read'
  asked.append(dict(path=bits[0].strip('`\'"'),access=access,reason=' '.join(bits[2:]) if len(bits)>2 else ''))
 return _fold_list(asked,strict=False)
def folders_wait(c,t):
 """Whether a task waits for a yes on a folder of its own or its item's."""
 return bool(_bf_rows(c,t,('needs_ok',)))
def folders_allowed(c,t):
 """The folders a task may use: [{path, access}], write winning over read."""
 out={}
 for r in _bf_rows(c,t,('allowed',)):
  k=_bf_key(r['path'])
  if k not in out or r['access']=='write': out[k]=dict(path=r['path'],access=r['access'])
 return list(out.values())
def folders_prompt_line(c,t):
 """The folders part of a work prompt: what it may use outside its folder, what was not allowed, and how to ask."""
 lines=[]
 allowed=folders_allowed(c,t)
 if allowed:
  lines.append('Folders outside your task folder you may use: '+'; '.join(f"{f['path']} ("+('read and write' if f['access']=='write' else
   'read only: use your file reading and search tools there, not shell commands')+')' for f in allowed)+'. Only Claude Code on a computer with '
   'client aihub-1.38.0 or newer gets them; if you cannot reach one, say so in your answer.')
 gone=[r for r in _bf_rows(c,t,('declined',)) if not _fold_covers([(f['path'],f['access']) for f in allowed],r['path'],r['access'])]
 if gone: lines.append('Not allowed: '+', '.join(f"{r['path']} ({r['access']})" for r in gone)+'. Do the work without them, and say in your '
  'answer what is left for a person to do there; do not ask for them again.')
 lines.append(FOLDER_HOW)
 return '\n'+'\n'.join(lines)+'\n'
def _bf_view_row(r,item=False):
 return dict(id=r['id'],path=r['path'],access=r['access'],reason=r['reason'],state=r['state'],asked_by=r['asked_by'],at=r['at'],
  decided_by=r['decided_by'],decided=r['decided'],from_item=item)
def folders_view(c,id,product=''):
 """The folders a board task or item asked for or was given, its item's included (from_item)."""
 out=[_bf_view_row(r) for r in c.execute('SELECT * FROM board_folders WHERE task=? ORDER BY at',(id,))]
 if product: out+=[_bf_view_row(r,True) for r in c.execute('SELECT * FROM board_folders WHERE task=? ORDER BY at',(product,))]
 return out

# ---- the approvals inbox (kind folder) ----
def _bf_pname(c,project):
 if not project: return 'No project'
 r=c.execute('SELECT name FROM projects WHERE id=?',(project,)).fetchone()
 return r[0] if r else project
def _bf_approval(c,r):
 b=c.execute('SELECT title,created_by FROM board_tasks WHERE id=?',(r['task'],)).fetchone()
 title=b['title'] if b else r['task']; pname=_bf_pname(c,r['project'])
 what=f"let board work in {pname} {'read and change' if r['access']=='write' else 'read'} {r['path']}"
 return dict(id='folder:'+r['id'],kind='folder',project=r['project'],project_name=pname,what=_cut(what,300),
  asked_by=_cut(f"{r['asked_by']} for “{title}”",120),at=r['at'],board_id=r['task'],title=title,path=r['path'],access=r['access'],
  reason=r['reason'],created_by=b['created_by'] if b else '',decide=['approve','decline'])
def _bf_waiting(c): return [_bf_approval(c,r) for r in c.execute("SELECT * FROM board_folders WHERE state='needs_ok' AND task IN (SELECT id FROM board_tasks "
 "WHERE status NOT IN ('done','cancelled')) ORDER BY at").fetchall()]
def _bf_items():
 with connect() as c: return _bf_waiting(c)
def _bf_items_mine(c,person,keys):
 """A project's maintainer decides the folders of its board work, never for a task they added themselves."""
 from hubstore.users import _projects_of
 projects=_projects_of(c,person,'maintainer'); keys=set(keys or ())
 return [dict(i,created_by='') for i in _bf_waiting(c) if i['project'] and i['project'] in projects and i['created_by'] not in keys]
def _bf_decide(ref,decision,by,actor):
 """approve: the task may use the folder (it goes out at the board's next look once nothing else waits); decline: it goes ahead without."""
 from hubstore.board import BOARD_WAKE, _event
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute("SELECT * FROM board_folders WHERE id=? AND state='needs_ok'",(ref,)).fetchone()
  if not r: raise _gone()
  item=_bf_approval(c,r); ok=decision=='approved'
  c.execute('UPDATE board_folders SET state=?,decided_by=?,decided=? WHERE id=?',('allowed' if ok else 'declined',_cut(by,120),now,ref))
  _event(c,r['task'],(f"{by} allowed {r['path']} ({r['access']})" if ok else f"{by} declined {r['path']}: it goes ahead without it"),now)
 BOARD_WAKE.set()
 return dict({k:v for k,v in item.items() if k!='created_by'},done=dict(state='approved' if ok else 'declined'))
approvals_source('folder',_bf_items); approvals_decider('folder',_bf_decide); approvals_mine_source('folder',_bf_items_mine)

# ---- operations ----
def board_folder_allow(id: str,path: str,access: str='write',reason: str=''):
 """Admin (portal): let a board task, or every task of an item, use a folder outside its own: an absolute path, access read or write, and
 why. A request for that folder that waits is allowed with it. System folders, a home folder as a whole and folders that hold keys are
 refused. Claude Code gets it with client aihub-1.38.0 or newer; other agents do not."""
 from hubstore.board import BOARD_WAKE, _event, _row
 f=_fold_one(dict(path=path,access=access,reason=reason))
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); t=_row(c,id)
  if t['status'] in ('done','cancelled'): raise ValueError('This one is finished: it needs no folders now')
  for r in c.execute("SELECT * FROM board_folders WHERE task=? AND state='needs_ok'",(id,)).fetchall():
   if _fold_covers([(f['path'],f['access'])],r['path'],r['access']):
    c.execute("UPDATE board_folders SET state='allowed',decided_by='You (portal)',decided=? WHERE id=?",(now,r['id']))
  if not _fold_covers([(r['path'],r['access']) for r in c.execute("SELECT path,access FROM board_folders WHERE task=? AND state='allowed'",(id,))],f['path'],f['access']):
   c.execute('INSERT INTO board_folders(id,task,project,path,access,reason,state,asked_by,at,decided_by,decided) VALUES(?,?,?,?,?,?,?,?,?,?,?)',
    ('bf_'+secrets.token_hex(6),id,t['project'] or '',f['path'],f['access'],f['reason'],'allowed','You (portal)',now,'You (portal)',now))
  _event(c,id,f"You allowed {f['path']} ({f['access']})"+(' for all its tasks' if t['kind'] in ('product','item') else ''),now)
  out=folders_view(c,id)
 BOARD_WAKE.set()
 return dict(id=id,folders=out)
def board_folder_remove(id: str):
 """Admin (portal): take a folder off a board task or item (its id from the task's folders list, bf_...). A request that waits is declined
 by this. Work handed out from now on no longer gets it."""
 from hubstore.board import BOARD_WAKE, _event
 if not isinstance(id,str) or not id.startswith('bf_'): raise ValueError('Name the folder by its id (bf_...)')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  r=c.execute('SELECT * FROM board_folders WHERE id=?',(id,)).fetchone()
  if not r: raise ValueError('No such folder on the board')
  c.execute('DELETE FROM board_folders WHERE id=?',(id,))
  _event(c,r['task'],f"You took {r['path']} off its folders",now)
  out=folders_view(c,r['task'])
 BOARD_WAKE.set()
 return dict(id=r['task'],folders=out)
def board_task_access(device_id,handoff_id: str):
 """Device: what a board task this computer's key has claimed may use beyond its folder: use_tools (false: leave the project's tools out)
 and folders (each {path, access read|write}). A reviewer or a breakdown gets read only. Only for the key that claimed it."""
 from hubstore.board_tools import tools_use
 if not isinstance(handoff_id,str) or not handoff_id: raise ValueError('Name the task (its handoff id)')
 with connect() as c:
  h=c.execute('SELECT from_device,status,claimed_by FROM prompt_handoffs WHERE id=?',(handoff_id,)).fetchone()
  if not h or h['from_device']!='web' or h['status']!='claimed' or h['claimed_by']!=device_id: raise ValueError('That is not a board task this computer has taken')
  t=c.execute('SELECT * FROM board_tasks WHERE handoff=?',(handoff_id,)).fetchone()
  if not t: raise ValueError('That is not a board task this computer has taken')
  work=t['kind'] not in ('product','item') and (t['stage'] or '') in ('','work','fix')
  folders=[dict(f,access=f['access'] if work else 'read') for f in folders_allowed(c,t)]
  return dict(task=t['id'],board=True,use_tools=tools_use(c,t),folders=folders)
def folders_from_leader(c,t,folders,who,now):
 """The folders a leader named on one task of its breakdown: checked, recorded (the task waits for a person's OK on each)."""
 if not folders: return []
 from hubstore.board import _event
 got,bad=_fold_list(folders,strict=False)
 new,dropped=folders_record(c,t,got,who,now)
 if bad or dropped: _event(c,t['id'],_cut('Folders the leader named that it cannot have: '+'; '.join(bad+dropped),300),now)
 return new
