"""Projects in groups (hub 1.295.0; hubweb/project_group_ops.py, static/js/project-groups.js, docs/projects-in-groups.md): a project can have a group (a name of one's own), a
colour and a mark (one emoji, or one or two letters or digits), which help the eye in every list that names it. Nothing else follows from them: no right, no order of work.

- One table, project_looks, with a row only where something is set. It goes along with a copy, with an export and with a restore, and goes with the project.
- list_projects says group, colour and mark where they are set; a key is told the group alone (hubstore/access.py scoped), so that an agent knows it.
- Who sets them: who may change the project's name (projects._rename_by). Several at once (project_sort_set) is the owners'.
- project_sort_ideas works out suggestions from names and links, by rules. Nothing is put into a group without a person.
The order of the groups and the closed ones are each person's own (static/js/prefs-sync.js), not here."""
import re, time, unicodedata
from hubstore.db import connect
from hubstore.lookups import project

PL_GROUP_MAX=40; PL_MANY=2000; PL_IDEAS=12
PL_COLOURS=('green','teal','blue','purple','pink','red','amber','grey')   # static/style.css .pg-c-..., each from the theme's own colours
with connect() as c:
 c.execute("CREATE TABLE IF NOT EXISTS project_looks(project TEXT PRIMARY KEY,grp TEXT NOT NULL DEFAULT '',colour TEXT NOT NULL DEFAULT '',mark TEXT NOT NULL DEFAULT '',updated REAL NOT NULL,by_whom TEXT NOT NULL DEFAULT '')")

def pl_looks(c):
 """{project: {group, colour, mark}}, each only where it is set (list_projects)."""
 return {r['project']:{k:v for k,v in (('group',r['grp']),('colour',r['colour']),('mark',r['mark'])) if v} for r in c.execute('SELECT project,grp,colour,mark FROM project_looks')}
def pl_for_key(rows):
 """What a key hears of list_projects: the group, and nothing of how it looks in the portal."""
 for r in rows:
  if isinstance(r,dict): r.pop('colour',None); r.pop('mark',None)
 return rows

# ---- what may stand there -------------------------------------------------------------------------------------------------------------------
_JOIN,_LOOK,_KEYCAP=chr(0x200d),chr(0xfe0f),chr(0x20e3)
def _plain(text,name):
 if not isinstance(text,str): raise ValueError(f'{name} must be text')
 return ' '.join(''.join(ch for ch in text if ch in ' \t\n' or ch in (_JOIN,_LOOK) or unicodedata.category(ch) not in ('Cc','Cf','Cs','Co') or 0xe0020<=ord(ch)<=0xe007f).split())
def pl_group(name):
 name=_plain(name,'The group')
 if len(name)>PL_GROUP_MAX: raise ValueError(f"A group's name is at most {PL_GROUP_MAX} characters. This one has {len(name)}")
 return name
def _emoji(mark):
 """Whether this is one emoji: a sign, with its skin tone, its look and what is joined to it, or a flag, or a keycap."""
 if len(mark)>16: return False
 if len(mark) in (2,3) and mark[0] in '0123456789#*' and mark[-1]==_KEYCAP and mark[1:-1] in ('',_LOOK): return True
 for part in mark.split(_JOIN):
  part=''.join(ch for ch in part if ch!=_LOOK and not 0x1f3fb<=ord(ch)<=0x1f3ff and not 0xe0020<=ord(ch)<=0xe007f)
  if len(part)==2 and all(0x1f1e6<=ord(ch)<=0x1f1ff for ch in part): continue
  if len(part)!=1 or not (ord(part)>=0x2190 and (unicodedata.category(part) in ('So','Sm','Po','Sk') or 0x1f000<=ord(part)<=0x1ffff) or part in (chr(0xa9),chr(0xae),chr(0x203c),chr(0x2049))): return False
 return True
def pl_mark(mark):
 mark=_plain(mark,'The mark')
 if not mark: return ''
 letters=unicodedata.normalize('NFC',mark)
 if len(letters)<=2 and letters.isalnum(): return letters
 if _emoji(mark): return mark
 raise ValueError('A mark is one emoji, or one or two letters')
def pl_colour(colour):
 if not isinstance(colour,str) or colour and colour not in PL_COLOURS: raise ValueError('The colour is one of: '+', '.join(PL_COLOURS))
 return colour
def _spelled(c,name,but=()):
 """The group as it is spelled already, so "homelab" joins "Homelab". but: projects that are being moved, which no longer say how."""
 if not name: return ''
 for r in c.execute("SELECT project,grp FROM project_looks WHERE grp<>'' ORDER BY updated DESC,project"):
  if r['project'] not in but and r['grp'].casefold()==name.casefold(): return r['grp']
 return name
def _pl_put(c,pid,now,by,**new):
 """Keep what changed; answers (before, after), each {group, colour, mark}. A row with nothing in it goes."""
 r=c.execute('SELECT * FROM project_looks WHERE project=?',(pid,)).fetchone(); was=dict(group=r['grp'],colour=r['colour'],mark=r['mark']) if r else dict(group='',colour='',mark=''); now_=dict(was,**new)
 if now_!=was:
  if any(now_.values()): c.execute('INSERT OR REPLACE INTO project_looks(project,grp,colour,mark,updated,by_whom) VALUES(?,?,?,?,?,?)',(pid,now_['group'],now_['colour'],now_['mark'],now,str(by)[:120]))
  else: c.execute('DELETE FROM project_looks WHERE project=?',(pid,))
 return was,now_

# ---- setting it ------------------------------------------------------------------------------------------------------------------------------
def project_look_set(project_id: str,group: str | None=None,colour: str | None=None,mark: str | None=None,auth: str='',_actor=None):
 """Set a project's group (a name of up to 40 characters), colour (green, teal, blue, purple, pink, red, amber or grey) and mark (one emoji, or one or two letters). '' takes
 one away, and what is left out stays. The hub's owners may, and on a hub for several people the project's maintainers (the hub names the caller)."""
 from hubstore.policy import Forbidden
 from hubstore.projects import _rename_by
 new={}
 if group is not None: new['group']=pl_group(group)
 if colour is not None: new['colour']=pl_colour(colour)
 if mark is not None: new['mark']=pl_mark(mark)
 if not new: raise ValueError('Say a group, a colour or a mark')
 now=time.time()
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); project(c,project_id)
  try: by=_rename_by(c,project_id,auth,_actor)
  except Forbidden: raise Forbidden("Only an owner or one of the project's maintainers sets its group, colour and mark, in the portal")
  if new.get('group'): new['group']=_spelled(c,new['group'],(project_id,))
  was,got=_pl_put(c,project_id,now,by,**new)
 return dict(project=project_id,**got,was=was)
def project_sort_set(groups: dict,_actor=None):
 """Admin (portal), owners: put several projects into groups at once, all or none: {project id: group}, '' for no group. A project that was deleted since is left out (gone).
 Answers was, {project id: the group before}, which this takes again for Undo."""
 if not isinstance(groups,dict) or not groups or len(groups)>PL_MANY or not all(isinstance(k,str) for k in groups): raise ValueError('Say which projects, and the group of each')
 from hubstore.admins import admin_name
 want={k:pl_group(v) for k,v in groups.items()}; now=time.time(); by=admin_name(_actor) if _actor else 'web'; was={}; gone=[]
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); have={r[0] for r in c.execute('SELECT id FROM projects')}; names={}
  for g in want.values():
   if g.casefold() not in names: names[g.casefold()]=_spelled(c,g,want)
  for pid,g in want.items():
   if pid not in have: gone.append(pid); continue
   before,after=_pl_put(c,pid,now,by,group=names[g.casefold()])
   if before!=after: was[pid]=before['group']
 return dict(changed=len(was),was=was,gone=gone)

# ---- suggestions -----------------------------------------------------------------------------------------------------------------------------
_COMMON=frozenset('''the and for with from into of to in on at my our your new old test tests demo copy project projects app apps site web hub tool tools main final draft v1 v2 v3 a an is it
 der die das und mit von fuer neu alt projekt el la de del y para nuevo le les et du des nouveau projet'''.split())
def _words(name): return [w for w in re.split(r'[^\w]+|_+',name) if w]
def _telling(w): return len(w)>=3 and w.casefold() not in _COMMON and not w.isdigit()
def pl_ideas(rows,groups,links):
 """The suggestions: rows [{id, name}] without a group, groups the names that are there, links [(id, id)]. Each project stands in one of them at most, and a new group has at least
 two: first those that share a word with a group that is there, then the same first words, then a word their names share, then linked ones."""
 left={r['id']:r['name'] for r in rows}; words={i:_words(n) for i,n in left.items()}; low={i:[w.casefold() for w in ws] for i,ws in words.items()}; out=[]; taken={g.casefold() for g in groups}
 def say(name,ids,why,there=False):
  ids=[i for i in ids if i in left]
  if len(ids)<(1 if there else 2) or not there and name.casefold() in taken: return
  taken.add(name.casefold()); out.append(dict(group=name[:PL_GROUP_MAX].strip(),projects=ids,why=why,there=there))
  for i in ids: del left[i]
 for g in sorted(groups,key=str.casefold):
  keys={w.casefold() for w in _words(g) if _telling(w)}
  say(g,[i for i in left if keys&set(low[i])],'their names share a word with this group',True)
 starts={}
 for i in left:
  for n in (3,2,1):
   if len(low[i])>=n and _telling(words[i][0]): starts.setdefault(tuple(low[i][:n]),[]).append(i)
 # the most projects first, and of the same projects the longest beginning
 for key,ids in sorted(starts.items(),key=lambda x:(-len(x[1]),-len(x[0]),x[0])): say(' '.join(words[ids[0]][:len(key)]),ids,'their names begin the same')
 shared={}
 for i in left:
  for w in dict.fromkeys(low[i]):
   if _telling(w): shared.setdefault(w,[]).append(i)
 for w,ids in sorted(shared.items(),key=lambda x:(-len(x[1]),-len(x[0]),x[0])): say(next(x for x in words[ids[0]] if x.casefold()==w),ids,'their names share a word')
 near={}
 for a,b in links:
  if a in left and b in left: near.setdefault(a,set()).add(b); near.setdefault(b,set()).add(a)
 for i in sorted(near,key=lambda i:(-len(near[i]),i)):
  if i not in left: continue
  ids,todo=[i],[i]
  while todo:
   for b in sorted(near[todo.pop()]):
    if b not in ids: ids.append(b); todo.append(b)
  say(left[i],ids,'they are linked to each other')
 return out[:PL_IDEAS]
def project_sort_ideas(_actor=None):
 """Admin (portal), owners: which projects without a group could go together: [{group, projects, why, there}], there when that group exists. From their names and links, by rules.
 Changes nothing."""
 with connect() as c:
  looks=pl_looks(c); away={r[0] for r in c.execute('SELECT project FROM project_flags')}
  rows=[dict(id=r['id'],name=r['name']) for r in c.execute('SELECT id,name FROM projects ORDER BY updated DESC,id') if r['id'] not in away and not looks.get(r['id'],{}).get('group')]
  try: links=[(r[0],r[1]) for r in c.execute('SELECT first_id,second_id FROM related_projects ORDER BY first_id,second_id')]
  except Exception: links=[]   # made at its first use (projects._link_table)
 return dict(ideas=pl_ideas(rows,sorted({x['group'] for x in looks.values() if x.get('group')}),links))
