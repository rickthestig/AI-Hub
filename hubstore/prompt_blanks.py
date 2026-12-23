"""Prompts with blanks (hub 1.244.0; docs/prompt-blanks.md): a saved prompt, a routine or a task template may hold blanks such as {{file}} or
{{goal}}. Using it asks for them (static/js/prompt-blanks.js) and the finished text goes out.

- A text has blanks only when its owner said so: a row in prompt_blanks (a routine) or the fields of a template (hubstore/task_templates.py).
  Without it {{...}} is ordinary text and goes out as it is, as it did before this version; the same goes for an older hub after a rollback,
  which does not know these tables.
- A blank is {{name}}: letters, digits, spaces, _ and -, starting with a letter, up to 40 characters. The same name twice is one question, in
  capitals or not. ${{ ... }} (GitHub Actions) and names with a dot or a pipe are left alone.
- Each has a kind: text, long (several lines), list (pick one of its choices), project or computer (picked from the hub's; the answer is kept by
  id and written with its name when the text goes out), and may have a default.
- A routine that runs by itself (a schedule, or a recipe that a save or a failed check starts) runs with the defaults, so each blank must have one
  when it is saved. An event rule that runs a saved prompt uses them too; a blank with none makes that run fail with the reason, and nothing is
  sent.
- One sent later (hubstore/send_later.py) is asked for its blanks when it is kept, and that finished text goes out at its time.
- What a person last answered is remembered for them (blank_answers), except a value that looks like a password or key.
- hubstore/routines.py is unchanged: this module uses its hooks (SAVERS, VIEWS, DELETES, SENDERS), and hubstore/recipes.py asks pb_text for the
  owner's extra words."""
import contextvars, inspect, json, re, time
from hubstore.db import connect
from hubstore.prompt_handoffs import PROMPT_MAX
from hubstore.undo import _undo_portal
from hubstore import recipes as _recipes, routines as _rt

PB_MAX=12; PB_CHOICES=30; PB_CHOICE_MAX=200; PB_TEXT_MAX=500; PB_LONG_MAX=4000; PB_HELP_MAX=200; PB_KEEP_DAYS=400
PB_KINDS=('text','long','list','project','computer')
PB_RE=re.compile(r'(\$?)\{\{[ \t]*([^\W\d_][\w -]{0,39}?)[ \t]*\}\}')   # static/js/prompt-blanks.js has the same rule
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS prompt_blanks(routine TEXT PRIMARY KEY,fields TEXT NOT NULL DEFAULT '[]',updated REAL NOT NULL);
 CREATE TABLE IF NOT EXISTS blank_answers(person TEXT NOT NULL,what TEXT NOT NULL,answers TEXT NOT NULL,at REAL NOT NULL,PRIMARY KEY(person,what));
 ''')

# ---- the text ----------------------------------------------------------------------------------------------------------------------------
def pb_key(name): return ' '.join(str(name).split()).casefold()
def pb_names(text):
 """The blanks a text holds, in the order they first appear."""
 out={}
 for m in PB_RE.finditer(text or ''):
  if not m.group(1): out.setdefault(pb_key(m.group(2)),' '.join(m.group(2).split()))
 return list(out.values())
def pb_fields(c,fields,text):
 """The blanks of `text` as kept: what the owner set for each, those left unset as one line of text, and nothing the text does not name."""
 if not isinstance(fields,list) or any(not isinstance(f,dict) for f in fields): raise ValueError('fields is a list of blanks, each {name, kind, default, choices, help}')
 names=pb_names(text)
 if len(names)>PB_MAX: raise ValueError(f'A text has up to {PB_MAX} blanks')
 given={pb_key(f.get('name') or ''):f for f in fields}; out=[]
 for name in names:
  f=given.get(pb_key(name)) or {}; kind=f.get('kind') or 'text'
  if kind not in PB_KINDS: raise ValueError('A blank is '+', '.join(PB_KINDS))
  d=dict(name=name,kind=kind)
  if kind=='list':
   raw=f.get('choices') or []
   if not isinstance(raw,list) or any(not isinstance(x,str) for x in raw): raise ValueError('choices is a list of texts')
   seen=list(dict.fromkeys(' '.join(x.split()) for x in raw if x.strip()))
   if not seen: raise ValueError(f'The list for "{name}" is empty: write what to pick from, one a line')
   if len(seen)>PB_CHOICES or any(len(x)>PB_CHOICE_MAX for x in seen): raise ValueError(f'A list has up to {PB_CHOICES} lines of up to {PB_CHOICE_MAX} characters')
   d['choices']=seen
  if f.get('help'):
   if not isinstance(f['help'],str) or len(f['help'])>PB_HELP_MAX: raise ValueError(f'The hint of a blank has up to {PB_HELP_MAX} characters')
   d['help']=' '.join(f['help'].split())
  if f.get('default') not in (None,''): d['default']=_pb_value(c,d,f['default'])
  out.append(d)
 return out
def _pb_value(c,f,v,strict=True):
 """One answer as it is kept. '' when nothing was written."""
 name=f['name']
 if not isinstance(v,str): raise ValueError(f'The answer for "{name}" must be text')
 if f['kind']=='long':
  v=v.replace('\r\n','\n').replace('\r','\n').strip('\n')
  if len(v)>PB_LONG_MAX: raise ValueError(f'"{name}" is limited to {PB_LONG_MAX} characters')
  return v if v.strip() else ''
 v=' '.join(v.split())
 if not v: return ''
 if f['kind']=='text' and len(v)>PB_TEXT_MAX: raise ValueError(f'"{name}" is limited to {PB_TEXT_MAX} characters')
 if not strict: return v
 if f['kind']=='list' and v not in f['choices']: raise ValueError(f'"{name}" must be one of its choices')
 if f['kind'] in ('project','computer'): _pb_words(c,f,v)
 return v
def _pb_words(c,f,v):
 """An answer as it reads in the finished text: a project as its name and id, a computer by its name."""
 if f['kind']=='project':
  p=c.execute('SELECT id,name FROM projects WHERE id=?',(v,)).fetchone()
  if not p: raise ValueError(f'"{f["name"]}" names a project that is not there any more: pick another')
  return f"{p['name']} ({p['id']})"
 if f['kind']=='computer':
  from hubstore.lookups import _pc_clients, _pc_name
  rows=_pc_clients(c,v) if v.startswith('pc-') else []
  if not rows: raise ValueError(f'"{f["name"]}" names a computer that is not there any more: pick another')
  return _pc_name(rows,v)
 return v
def pb_values(c,fields,values,strict=True):
 """What was answered, for these blanks only: {name: answer}, leaving out empty ones."""
 if values is None: values={}
 if not isinstance(values,dict): raise ValueError('values is an object: the name of a blank and its answer')
 given={pb_key(k):v for k,v in values.items()}; out={}
 for f in fields:
  v=given.get(pb_key(f['name']))
  if v is None: continue
  v=_pb_value(c,f,v,strict)
  if v: out[f['name']]=v
 return out
def pb_missing(fields,values): return [f['name'] for f in fields if not (values.get(f['name']) or f.get('default'))]
def pb_need(fields,values):
 no=pb_missing(fields,values)
 if no: raise ValueError('Fill in '+', '.join(f'"{x}"' for x in no)+' first')
def pb_fill(c,text,fields,values):
 """The finished text: every blank replaced once (a {{...}} inside an answer stays as it was typed). ValueError when one has no answer."""
 pb_need(fields,values); words={pb_key(f['name']):_pb_words(c,f,values.get(f['name']) or f['default']) for f in fields}
 return PB_RE.sub(lambda m: m.group(0) if m.group(1) or pb_key(m.group(2)) not in words else words[pb_key(m.group(2))],text or '')

# ---- the last answers --------------------------------------------------------------------------------------------------------------------
def pb_remember(c,person,what,fields,values):
 """Keep what this person answered, for the next time they use it. Nothing that looks like a password or key."""
 from hubstore.secret_checks import find
 keep={f['name']:values[f['name']] for f in fields if values.get(f['name']) and not find(f"{f['name']}={values[f['name']]}") and not find(values[f['name']])}
 now=time.time(); c.execute('DELETE FROM blank_answers WHERE at<?',(now-PB_KEEP_DAYS*86400,))
 c.execute('INSERT INTO blank_answers(person,what,answers,at) VALUES(?,?,?,?) ON CONFLICT(person,what) DO UPDATE SET answers=excluded.answers,at=excluded.at',
           (person,what,json.dumps(keep,ensure_ascii=False),now))
def pb_last(c,person,what,fields):
 """What this person answered last time, as far as the blanks still are and still take it."""
 r=c.execute('SELECT answers FROM blank_answers WHERE person=? AND what=?',(person,what)).fetchone(); out={}
 for f in fields if r else []:
  try: out.update(pb_values(c,[f],json.loads(r[0])))
  except ValueError: pass   # a project that is gone, a choice taken off the list
 return out
def pb_forget(c,what): c.execute('DELETE FROM blank_answers WHERE what=?',(what,))
def pb_forget_person(c,user): c.execute('DELETE FROM blank_answers WHERE person=?',(user,))

# ---- routines and saved prompts ----------------------------------------------------------------------------------------------------------
_PENDING=contextvars.ContextVar('prompt_blanks',default=None)   # what routine_blanks_save saves with the routine, in the same transaction
_SAVE=tuple(inspect.signature(_rt.routine_save).parameters)
def _pb_row(c,id):
 r=c.execute('SELECT fields FROM prompt_blanks WHERE routine=?',(id,)).fetchone()
 return json.loads(r[0] or '[]') if r else None
def _pb_alone(c,r):
 """Whether the routine runs by itself: a schedule, or a recipe that something else than a schedule starts."""
 x=c.execute('SELECT trigger FROM recipes WHERE routine=?',(r['id'],)).fetchone()
 return bool(r['schedule']) or bool(x and x[0]!='schedule')
def _pb_saved(c,id,recipe,target,enabled):
 """routine_save's hook: keep the blanks that came with it, or fit the ones it had to the text as it is now."""
 r=c.execute('SELECT * FROM routines WHERE id=?',(id,)).fetchone(); new=_PENDING.get(); fields=_pb_row(c,id)
 if new is not None: fields=pb_fields(c,new['fields'],r['prompt']) if new['fields'] is not None else []
 elif fields is None: return
 elif [f['name'] for f in fields]!=pb_names(r['prompt']): fields=pb_fields(c,fields,r['prompt'])
 if not fields: c.execute('DELETE FROM prompt_blanks WHERE routine=?',(id,)); pb_forget(c,'routine:'+id); return
 if enabled and _pb_alone(c,r):   # turning one off always works, also when a project it names is gone
  no=pb_missing(fields,{})
  if no: raise ValueError('This runs by itself, so nobody is there to ask: fill in '+', '.join(f'"{x}"' for x in no)+', or choose "Only when I press Send now"')
  if len(pb_fill(c,r['prompt'],fields,{}))>PROMPT_MAX: raise ValueError(f'With its blanks filled in the text is longer than {PROMPT_MAX} characters')
 c.execute('INSERT INTO prompt_blanks(routine,fields,updated) VALUES(?,?,?) ON CONFLICT(routine) DO UPDATE SET fields=excluded.fields,updated=excluded.updated',
           (id,json.dumps(fields,ensure_ascii=False),time.time()))
def _pb_view(c,r):
 fields=_pb_row(c,r['id'])
 return dict(blanks=fields) if fields else {}
def _pb_deleted(c,id): c.execute('DELETE FROM prompt_blanks WHERE routine=?',(id,)); pb_forget(c,'routine:'+id)
def _pb_send(r,how,now):
 """routines._send's first look: a routine with blanks goes out with them filled in, as an ordinary run (a recipe's too). None when it has none."""
 if isinstance(r,dict) and r.get('blanks_done'): return None
 with connect() as c:
  fields=_pb_row(c,r['id'])
  if not fields: return None
  try: text=pb_fill(c,r['prompt'],fields,{}); no=''
  except ValueError as e: no=f'{e} (Edit). Nothing was sent'
 if not no: return _rt._send(dict(r,prompt=text,blanks_done=True),how,now)
 return pb_failed(r,how,now,no)
def pb_failed(r,how,now,why):
 """A run that could not go out for its blanks: in the routine's runs and the audit trail like any other that failed."""
 from hubstore.audit_trail import audit_trail_problem
 audit_trail_problem('routine_failed','refused','routine',why,key='web',target=r['name'],agent=r['agent'] or '',key_label='Routine',via='routine',detail=dict(routine=r['id'],how=how,sent_to=r['target'] or ''))
 with connect() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM routines WHERE id=?',(r['id'],)).fetchone(): return dict(routine=r['id'],outcome='failed',handoff='',detail=why)
  n=c.execute('INSERT INTO routine_runs(routine,at,how,outcome,detail) VALUES(?,?,?,?,?)',(r['id'],now,how,'failed',why)).lastrowid; _rt._trim(c,r['id'])
  return dict(_rt._run_view(c,c.execute('SELECT * FROM routine_runs WHERE id=?',(n,)).fetchone()),routine=r['id'])
def pb_text(r):
 """A routine's own words with its blanks filled in (hubstore/recipes.py puts them in a recipe's prompt)."""
 if not r['id'] or isinstance(r,dict) and r.get('blanks_done'): return r['prompt']
 with connect() as c:
  fields=_pb_row(c,r['id'])
  return pb_fill(c,r['prompt'],fields,{}) if fields else r['prompt']
_rt.SENDERS.insert(0,_pb_send); _rt.SAVERS.append(_pb_saved); _rt.VIEWS.append(_pb_view); _rt.DELETES.append(_pb_deleted)
_rt.UNDO_TABLES.append(('prompt_blanks','routine'))

def pb_later(c,id,values,actor):
 """send_later's look at a saved prompt, in its transaction: the finished text to keep for that time, '' for one without blanks or, with values left
 out, one whose blanks all have a default (it is read when it goes). A blank left open is refused now: nobody is there to ask later."""
 fields=_pb_row(c,id)
 if not fields: return ''
 vals=pb_values(c,fields,values); pb_need(fields,vals)
 if values is None: return ''
 text=pb_fill(c,_rt._get(c,id)['prompt'],fields,vals)
 if len(text)>PROMPT_MAX: raise ValueError(f'With its blanks filled in the text is longer than {PROMPT_MAX} characters')
 pb_remember(c,_undo_portal(c,actor)['person'],'routine:'+id,fields,vals); return text
def pb_run_later(id,text):
 """What was kept goes out: with its finished text, or as Send now would send it."""
 if not text: return _rt.routine_run(id)
 with connect() as c: r=dict(_rt._get(c,id),prompt=text,blanks_done=True)
 return _rt._send(r,'now',time.time())

# ---- the portal's operations -------------------------------------------------------------------------------------------------------------
def routine_blanks_save(routine: dict,fields: list | None=None):
 """Admin: routine_save for a text with blanks (docs/prompt-blanks.md). routine is what routine_save takes. fields: the blanks, each {name, kind
 text|long|list|project|computer, default, choices, help}; a {{name}} of the text left out of it is one line of text. fields null: the {{...}}
 of this text are not blanks, and it goes out as it is. One that runs by itself runs with the defaults, so it needs one for each blank."""
 if not isinstance(routine,dict) or any(k not in _SAVE for k in routine): raise ValueError('routine is what routine_save takes: '+', '.join(_SAVE))
 token=_PENDING.set(dict(fields=fields))
 try: return _rt.routine_save(**routine)
 finally: _PENDING.reset(token)
def routine_blanks_last(id: str,_actor=None):
 """Admin: what you answered last time you sent this saved prompt, where its blanks still take it."""
 with connect() as c:
  _rt._get(c,id); fields=_pb_row(c,id)
  return dict(answers=pb_last(c,_undo_portal(c,_actor)['person'],'routine:'+id,fields or []))
def routine_run_filled(id: str,values: dict | None=None,_actor=None):
 """Admin: send a saved prompt or routine now with these answers for its blanks (a blank left out takes its default). Its schedule and
 its defaults stay as they are; what you answered is remembered for you, for the next time."""
 with connect() as c:
  r=_rt._get(c,id); fields=_pb_row(c,id)
  if fields:
   vals=pb_values(c,fields,values); text=pb_fill(c,r['prompt'],fields,vals)
   if len(text)>PROMPT_MAX: raise ValueError(f'With its blanks filled in the text is longer than {PROMPT_MAX} characters')
 if not fields: return _rt.routine_run(id)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); pb_remember(c,_undo_portal(c,_actor)['person'],'routine:'+id,fields,vals)
 return _rt._send(dict(r,prompt=text,blanks_done=True),'now',time.time())
