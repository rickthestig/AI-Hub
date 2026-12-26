"""Task templates (hub 1.244.0; docs/prompt-blanks.md, "Task templates"): a board task or item kept for later, with its title, detail, size,
priority, what done means (acceptance criteria) and which agent gets it first. The board's Add box starts from one (static/js/task-templates.js),
and one is made there, or from a task that is already on the board (Save as template).

- A template is the hub's (project '') or one project's, which it is deleted with.
- Title, detail and criteria may hold blanks (hubstore/prompt_blanks.py): the Add box asks for them. fields null: {{...}} is ordinary text.
- how: item (the leader breaks it into tasks, as the Add box always did) or task (one ready task as written, small or big).
- agent is an entry of the board's list of agents, its first choice only: the board's own rules (routing, pause, budgets, usage, computers that are
  away) still decide, and when that agent cannot take it another does. An item's tasks follow their item's.
- Adding from one writes the task, its criteria and its first choice in one transaction: no agent starts on half of it, and a failure leaves nothing."""
import json, secrets, time
from hubstore.db import connect
from hubstore.acceptance import _clean as _criteria
from hubstore.formats import _cut
from hubstore.prompt_blanks import pb_fields, pb_fill, pb_forget, pb_last, pb_need, pb_remember, pb_values
from hubstore.undo import _undo_portal, undo_keep, undo_kind, undo_put
from hubstore import board as _bd

TT_MAX=200; TT_NAME_MAX=80
TT_ADD=('project_id','priority','depends','ask','use_tools','deploy_after','skip_review','deploy_target','files','not_before','not_before_tz','stop_at','plan_first','thinking','room')   # thinking: 1.268.0; room: 1.274.0
TT_FILL=('text','path','contains','check')   # what of a criterion may hold blanks
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS task_templates(id TEXT PRIMARY KEY,project TEXT NOT NULL DEFAULT '',name TEXT NOT NULL,title TEXT NOT NULL,detail TEXT NOT NULL DEFAULT '',
  how TEXT NOT NULL DEFAULT 'item',size TEXT NOT NULL DEFAULT 'small',priority INTEGER NOT NULL DEFAULT 2,criteria TEXT NOT NULL DEFAULT '[]',agent TEXT NOT NULL DEFAULT '',
  fields TEXT NOT NULL DEFAULT '',made_by TEXT NOT NULL DEFAULT '',created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS task_templates_project ON task_templates(project);
 CREATE TABLE IF NOT EXISTS board_first_choice(task TEXT PRIMARY KEY,agent TEXT NOT NULL,at REAL NOT NULL);
 ''')

def _tt_text(title,detail,criteria): return '\n'.join([title,detail,*(x[k] for x in criteria for k in TT_FILL if x.get(k))])
def _tt_agent(c,id):
 r=c.execute('SELECT id,label,target,agent FROM board_agents WHERE id=?',(id,)).fetchone() if id else None
 return r and (r['label'] or ' on '.join(x for x in (r['agent'] or 'any agent',_bd._target_label(c,r['target']).replace(' (computer)','') if r['target'] else 'any computer that has it')))
def _tt_view(c,r):
 fields=json.loads(r['fields']) if r['fields'] else None; p=c.execute('SELECT name FROM projects WHERE id=?',(r['project'],)).fetchone() if r['project'] else None
 label=_tt_agent(c,r['agent'])
 return dict(id=r['id'],project=r['project'],project_name=p[0] if p else '',name=r['name'],title=r['title'],detail=r['detail'],how=r['how'],size=r['size'],priority=r['priority'],
  criteria=json.loads(r['criteria'] or '[]'),agent=r['agent'],agent_label=label or '',agent_gone=bool(r['agent'] and not label),fields=fields,made_by=r['made_by'],created=r['created'],updated=r['updated'])
def _tt_get(c,id):
 r=c.execute('SELECT * FROM task_templates WHERE id=?',(id,)).fetchone() if isinstance(id,str) and id else None
 if not r: raise ValueError('No such task template')
 return r
def task_templates_list():
 """Admin: every task template, the hub's and each project's, with the agents one can name as its first choice."""
 with connect() as c:
  rows=c.execute('SELECT * FROM task_templates ORDER BY lower(name),id').fetchall()
  agents=[dict(id=r['id'],label=_tt_agent(c,r['id'])) for r in c.execute('SELECT id FROM board_agents ORDER BY id').fetchall()]
  return dict(templates=[_tt_view(c,r) for r in rows],agents=sorted(agents,key=lambda a:a['label'].casefold()),limits=dict(max=TT_MAX,name=TT_NAME_MAX))
def task_template_save(name: str,title: str,detail: str='',id: str='',project_id: str='',how: str='item',size: str='small',priority: int=2,
 criteria: list | None=None,agent: str='',fields: list | None=None,_actor=None):
 """Admin: keep a task template (no id), or change one. project_id: the project it is for, or empty for the whole hub. how: item (the leader breaks
 it into tasks) or task (one ready task, size small or big). criteria: what done means, as board_acceptance_set takes them. agent: the id of an
 agent on the board's list that gets it first, or empty. fields: the blanks of title, detail and criteria, each {name, kind text|long|list|
 project|computer, default, choices, help}; null when {{...}} in them is ordinary text."""
 if not isinstance(name,str) or not name.strip() or len(name.strip())>TT_NAME_MAX: raise ValueError(f'A template needs a name of up to {TT_NAME_MAX} characters')
 if how not in ('item','task'): raise ValueError('how is item (the leader breaks it into tasks) or task (one ready task, as written)')
 title,detail=_bd._clean_task(title,detail,size,priority); marks=_criteria(criteria or [])
 if not isinstance(project_id,str) or not isinstance(agent,str): raise ValueError('project_id and agent are ids')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); old=_tt_get(c,id) if id else None
  if project_id and not c.execute('SELECT 1 FROM projects WHERE id=?',(project_id,)).fetchone(): raise ValueError('Project not found')
  if agent and not _tt_agent(c,agent) and not (old and old['agent']==agent): raise ValueError('That agent is not on the board\'s list any more')
  if c.execute('SELECT 1 FROM task_templates WHERE lower(name)=lower(?) AND project=? AND id!=?',(name.strip(),project_id,id or '')).fetchone():
   raise ValueError(f'There is already a template named "{name.strip()}" here: give this one another name, or change that one')
  if not old and c.execute('SELECT count(*) FROM task_templates').fetchone()[0]>=TT_MAX: raise ValueError(f'A hub keeps up to {TT_MAX} task templates: delete one first')
  kept=pb_fields(c,fields,_tt_text(title,detail,marks)) if fields is not None else []
  row=(project_id,name.strip(),title,detail,how,size if how=='task' else 'small',priority,json.dumps(marks,ensure_ascii=False),agent,json.dumps(kept,ensure_ascii=False) if kept else '',now)
  if old: c.execute('UPDATE task_templates SET project=?,name=?,title=?,detail=?,how=?,size=?,priority=?,criteria=?,agent=?,fields=?,updated=? WHERE id=?',(*row,id))
  else:
   id='tt_'+secrets.token_hex(6)
   c.execute('INSERT INTO task_templates(project,name,title,detail,how,size,priority,criteria,agent,fields,updated,id,made_by,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
    (*row,id,'' if not _actor else _undo_portal(c,_actor)['name'],now))
  return _tt_view(c,_tt_get(c,id))
def task_template_delete(id: str,undo: bool=False):
 """Admin: delete a task template. Tasks added from it stay. undo: keep it for an hour and answer with `undo`, the value undo_restore takes."""
 if not isinstance(undo,bool): raise ValueError('undo must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); r=_tt_get(c,id); token=undo_keep(c,'task_template',r['name'],dict(template=dict(r)),project=r['project'],who='web') if undo else ''
  c.execute('DELETE FROM task_templates WHERE id=?',(id,)); pb_forget(c,'template:'+id)
 return dict(deleted=True,name=r['name'],**({'undo':token} if token else {}))
def _tt_restore(c,p,ctx,row):
 r=p['template']
 if c.execute('SELECT 1 FROM task_templates WHERE id=?',(r['id'],)).fetchone(): raise ValueError('it is already back')
 if r['project'] and not c.execute('SELECT 1 FROM projects WHERE id=?',(r['project'],)).fetchone(): raise ValueError('its project was deleted')
 if c.execute('SELECT 1 FROM task_templates WHERE lower(name)=lower(?) AND project=?',(r['name'],r['project'])).fetchone(): raise ValueError('another template took its name')
 if c.execute('SELECT count(*) FROM task_templates').fetchone()[0]>=TT_MAX: raise ValueError(f'a hub keeps up to {TT_MAX} task templates: delete one first')
 undo_put(c,'task_templates',r)
undo_kind('task_template',_tt_restore,owner=True,noun=('task template','task templates'))
def task_template_last(id: str,_actor=None):
 """Admin: what you answered last time you used this template, where its blanks still take it."""
 with connect() as c:
  r=_tt_get(c,id)
  return dict(answers=pb_last(c,_undo_portal(c,_actor)['person'],'template:'+id,json.loads(r['fields'] or '[]')))
def task_template_use(id: str,values: dict | None=None,title: str | None=None,detail: str | None=None,add: dict | None=None,_actor=None):
 """Admin: put a task on the board from a template. values: the answers for its blanks. title and detail: the finished text as you changed it in
 the Add box (left out: the template's, filled in). add: what board_task_add also takes (project_id, priority, depends, ask, use_tools,
 deploy_after, deploy_target, skip_review, files, not_before, not_before_tz, plan_first); left out, the project and priority are the template's. Its criteria
 and first choice go with it."""
 add=add or {}
 if not isinstance(add,dict) or any(k not in TT_ADD for k in add): raise ValueError('add takes '+', '.join(TT_ADD))
 with connect() as c:
  r=_tt_get(c,id); fields=json.loads(r['fields'] or '[]'); vals=pb_values(c,fields,values); pb_need(fields,vals)
  fill=lambda s: pb_fill(c,s,fields,vals) if fields else s
  title=fill(r['title']) if title is None else title; detail=fill(r['detail']) if detail is None else detail
  if isinstance(title,str): title=' '.join(title.split())
  marks=json.loads(r['criteria'] or '[]')
  for x in marks:
   for k in TT_FILL:
    if x.get(k): x[k]=fill(x[k])
   x['text']=_cut(x['text'],300)   # only words for people: the others say what is checked, so one that is too long is refused below
  first=r['agent'] if _tt_agent(c,r['agent']) else ''; label=_tt_agent(c,first)
 marks=_criteria(marks); extra={k:v for k,v in add.items() if k not in ('project_id','priority','files','plan_first')}; look=add.get('plan_first') or False   # 1.264.0: look at the plan first
 if type(look) is not bool or look and r['how']=='task': raise ValueError('Only an item that the leader breaks into tasks has a plan to look at')
 def rest(c,id_,now):
  _bd._event(c,id_,f"From the template \"{r['name']}\"",now)
  if look:
   from hubstore.board_plans import plan_look; plan_look(c,id_,now)
  if marks: c.execute('INSERT INTO board_acceptance(task,criteria,updated,by) VALUES(?,?,?,?) ON CONFLICT(task) DO UPDATE SET criteria=excluded.criteria,updated=excluded.updated,by=excluded.by',(id_,json.dumps(marks,ensure_ascii=False),now,'template'))
  if first:
   c.execute('DELETE FROM board_first_choice WHERE task NOT IN (SELECT id FROM board_tasks)')
   c.execute('INSERT INTO board_first_choice(task,agent,at) VALUES(?,?,?) ON CONFLICT(task) DO UPDATE SET agent=excluded.agent',(id_,first,now)); _bd._event(c,id_,f'Goes to {label} first; another agent takes it when that one cannot',now)
  pb_remember(c,_undo_portal(c,_actor)['person'],'template:'+id,fields,vals) if fields else None
 t=_bd.board_add('web',title,detail,add.get('project_id',r['project']),r['size'],add.get('priority',r['priority']),kind=r['how'],_files=add.get('files') or (),_owner=(_actor or {}).get('user') or '',_also=rest,**extra)
 return dict(t,criteria=len(marks),first_choice=label or '')
def tt_first(c,t):
 """The agent a task goes to first, from the template it (or its item) was added with; '' for none (hubstore/board.py)."""
 for x in (t['id'],t['product']):
  r=c.execute('SELECT agent FROM board_first_choice WHERE task=?',(x,)).fetchone() if x else None
  if r: return r[0]
 return ''
_bd.FIRST_HOOKS.append(tt_first)
