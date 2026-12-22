"""Widgets (hub 1.92.0; docs/widgets.md): a section of panels at the top of Projects and Status in the portal and on a person's own page,
which each person arranges for themselves, and widgets they build.

- Pages (WG_PAGES): projects and status in the portal, me on a person's own page (multi-user hubs). Each page has built-in widgets
  (WG_DEFAULTS): the panels the hub always showed there, such as Right now, Approvals and Agents now. Anyone may take a built-in one off
  their page, put it back, reorder the page and make a widget small or wide. That choice is their layout (widget_layouts: one row per person
  and page; person '' is the hub's own account). Nothing a layout does changes what the panels show or who may act on them.
- Built widgets (widget_defs): live data (a read the hub already offers, WG_SOURCES, with a few filters and a display: number, list, bars,
  table, text or, from 1.97.0, a chart), a list of links (https only) or a note. From 1.97.0 a data widget may also keep only the rows where a
  column has a value (where: up to WG_WHERE_MAX conditions on the source's columns), and a chart counts the rows (or adds up their numbers)
  by day or by a column, as bars, a line over days or a donut. A widget only says what to read: the browser reads it with the viewer's own
  key or role when it shows, so a widget never shows anyone more than they could read already. A source the viewer may not read shows a
  short reason instead (usable false), and nobody may build a widget on a source they may not read.
- Parts (1.97.0, WG_PARTS): a built-in panel made of tiles, Right now on Projects, lets each person take any of its tiles off (layout
  hidden: {panel: [parts]}), as long as one stays; taking them all off is taking the panel off.
- One-person hub: the hub's own account arranges its pages and builds widgets. Nothing else shows.
- Multi-user hub: everyone arranges their own pages and, unless the owners turn it off (members_build), builds their own widgets: people on
  their own page from the sources the owners allow (member_sources), hub admins in the portal from the sources their role reads. Owners (the
  hub's own account and co-owners) also share a widget with everyone, set the layout people start with (for everyone, or for a group), and
  lock widgets so nobody but an owner takes them off. A person's own layout wins over a group's (their groups by name), a group's over
  everyone's, and that over the built-in one. Locked widgets are always on the page, and a built-in widget added in a later version joins the
  end of every layout that never had it, so a widget someone took off never comes back by itself.
- Records: these are portal operations (and the person's own page's), so the audit trail keeps every change like any other call; reading
  and arranging your own page are reads. A note's text goes through the hub's secret checks (area memories). A person's widgets and layouts
  go with their data (hubstore/data_rules.py: export and delete). New tables only."""
import json, secrets, time
from urllib.parse import urlsplit
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.teamwork import hub_mode
from hubstore.admins import admin_may, _owner_actor
from hubstore.admins import _role as _wg_admin_role
from hubstore.sso import _me as _wg_me
from hubstore.secret_checks import secret_gate, with_secrets
from hubstore.undo import undo_keep, undo_kind

WG_PAGES=dict(projects='portal',status='portal',me='me')
WG_PAGE_NAMES=dict(projects='Projects',status='Status',me='Your page')
WG_DEFAULTS=dict(
 projects=(('right-now','Right now','Saves today and this week, computers online, what waits for you and the latest save (the Animated look)'),
           ('approvals','Approvals','What waits for your yes, with the same buttons as Settings, Approvals'),
           ('agents-now','Agents now','What each agent on each computer is doing')),
 status=(('checks','Checks','The hub\'s checks and saves per day (the Animated look)'),),
 me=(('me-usage','Your usage','The tokens and cost your agents reported, when the owner shows people their usage'),
     ('me-approvals','Waiting for your yes','Deploys and removals waiting for you in the projects you maintain')))
WG_DEFAULT_IDS=frozenset(i for page in WG_DEFAULTS.values() for i,_,_ in page)
def _wg_src(label,op,me_op,filters,displays,text,needs=(),any_key=False,columns=(),by='',days=False):
 return dict(label=label,op=op,me_op=me_op,filters=tuple(filters),displays=tuple(displays),needs=tuple(needs),any_key=any_key,text=text,
  columns=tuple(columns),by=by,days=days)
# any_key: an operation every key may call (the member check still decides what it answers), so every admin role may build on it. The rest
# are portal operations: an admin role builds on them only when it may call them (admins.admin_may). me_op: the call on a person's own page.
# columns (1.97.0): the source's columns, in the order the browser fills a table's cells (static/js/widgets.js READERS), which a filter (where)
# and a chart's count (by) name; by: what a chart counts by unless the widget says; days: its rows carry a time, so a chart may count by day.
WG_SOURCES=dict(
 saves=_wg_src('Saves','project_activity_summary','project_activity_summary',('project','days'),('number','bars','chart','list','table'),'Saves per day in the projects you may read',any_key=True,
  columns=(('project','Project'),('saves','Saves')),by='day',days=True),
 projects=_wg_src('Projects','list_projects','list_projects',('words',),('list','number','table'),'Your projects, the newest save first',any_key=True,
  columns=(('project','Project'),('revision','Revision'),('when','Last save'))),
 computers=_wg_src('Computers','computers_list','computers_list',('words',),('list','number','table','chart'),'Computers, which are online and when each was last seen',any_key=True,
  columns=(('computer','Computer'),('now','Now'),('when','Last seen')),by='now'),
 agents=_wg_src('Agents','agent_status_list','',('project','computer','person','words'),('list','number','table','chart'),'What agents are doing now',
  columns=(('agent','Agent'),('computer','Computer'),('state','State'),('project','Project'),('task','Task')),by='state',days=True),
 waiting=_wg_src('Waiting for a yes','approvals_inbox','me_approvals',('project',),('list','number','table','chart'),'Approvals waiting for a yes',
  columns=(('what','What'),('project','Project'),('asked','Asked by'),('when','When')),by='project',days=True),
 handoffs=_wg_src('Quick tasks','prompt_handoffs_list','',('words',),('list','number','table','chart'),'Quick tasks (prompt handoffs) sent to computers',
  columns=(('task','Task'),('state','State'),('to','To'),('when','When')),by='state',days=True),
 activity=_wg_src('Activity','usage_days','',('person','days'),('number','bars','chart','table'),'Saves, handoffs and more per day, by who did them',
  columns=(('who','Who'),('done','Done')),by='day',days=True),
 memories=_wg_src('Memories','memory_find','memory_find',('project','words'),('list','table'),'Memories that match some words',needs=('words',),any_key=True,
  columns=(('memory','Memory'),('where','Where'),('text','Text'))),
 skills=_wg_src('Skills','skill_search','skill_search',('words',),('list','table'),'Skills that match some words',needs=('words',),any_key=True,
  columns=(('skill','Skill'),('about','About'))),
 state=_wg_src('Project state','project_state','project_state',('project',),('text',),"A project's living state page",needs=('project',),any_key=True),
 file=_wg_src('A file','read_file','read_file',('project','path'),('text',),'The start of one file in a project',needs=('project','path'),any_key=True),
 deploy=_wg_src('Deploy','deploy_status','deploy_status',('project',),('text',),'Whether the latest save of a project went live',needs=('project',),any_key=True),
 board=_wg_src('Board','board_list','',('project',),('list','number','table','chart'),'Tasks on the agent board',
  columns=(('task','Task'),('where','Where'),('when','Updated')),by='where',days=True),
 audit=_wg_src('Audit trail','audit_trail_list','',('project','person','words'),('list','table','number','chart'),'The newest audit trail entries',
  columns=(('call','Call'),('outcome','Outcome'),('who','Who'),('when','When')),by='outcome',days=True))
WG_FILTERS=dict(project='project',computer='computer',person='person',words='words to look for',days='number of days',path='file path')
WG_KINDS=('data','links','note'); WG_SIZES=('small','wide'); WG_DISPLAYS=('number','list','bars','table','text','chart')
WG_KEYS=frozenset({'kind','title','size','source','filters','display','refresh','rows','links','text','where','chart','by'})
WG_HOWS=('has','is','not','lacks')   # contains, is, is not, does not contain (case does not matter)
WG_CHARTS=('bars','line','donut'); WG_WHERE_MAX=3; WG_VALUE_MAX=120
WG_TIME_COLUMNS=frozenset({'when'})   # "33 min ago": a filter may use it, a chart counts by day instead
# Built-in panels made of parts a person may take off one by one (layout hidden), as long as one stays.
WG_PARTS={'right-now':(('saves','Saves'),('computers','Computers'),('waiting','Waiting for you'),('latest','Latest save'))}
WG_TITLE_MAX=80; WG_NOTE_MAX=4000; WG_LINKS_MAX=20; WG_URL_MAX=500; WG_LABEL_MAX=80; WG_SPEC_MAX=8192
WG_PER_PERSON=40; WG_LAYOUT_MAX=60; WG_ROWS_MAX=20; WG_DAYS_MAX=90; WG_REFRESH_MIN=30; WG_REFRESH_MAX=3600
WG_SETTING_KEYS=('default_layouts','group_layouts','locked','members_build','member_sources')
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS widget_defs(id TEXT PRIMARY KEY,owner TEXT NOT NULL,spec TEXT NOT NULL,shared INTEGER NOT NULL DEFAULT 0,created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS widget_defs_owner ON widget_defs(owner);
 CREATE TABLE IF NOT EXISTS widget_layouts(person TEXT NOT NULL,page TEXT NOT NULL,layout TEXT NOT NULL,updated REAL NOT NULL,PRIMARY KEY(person,page));
 CREATE TABLE IF NOT EXISTS widget_settings(id INTEGER PRIMARY KEY CHECK(id=1),data TEXT NOT NULL);
 ''')

# ---- who is asking ---------------------------------------------------------------------------------------------------------------------------
def _wg_portal(c,actor):
 """The portal's caller: the hub's own account (person '', an owner) or a hub admin signed in with team sign-in (server.py passes _actor)."""
 if not actor: return dict(person='',role='owner',key='web',surface='portal',owner=True,mode=hub_mode(c))
 role=actor.get('role') or ''
 return dict(person=actor.get('user') or '',role=role,key=actor.get('key') or 'web',surface='portal',owner=role=='owner',mode=hub_mode(c))
def _wg_person(c,key):
 """A person on their own page (multi-user hubs). Only the sources offered there count, whatever their admin role; a co-owner still builds
 when people may not and is never held by a lock, as in the portal."""
 p=_wg_me(c,key)
 role=_wg_admin_role(c,p['id'])
 return dict(person=p['id'],role=role,key=key,surface='me',owner=role=='owner',mode='multi',name=p['name'])
def _wg_pages(ctx): return [p for p,s in WG_PAGES.items() if s==ctx['surface']]
def _wg_page(ctx,page):
 if page not in WG_PAGES: raise ValueError(f"page must be one of {', '.join(WG_PAGES)}")
 if WG_PAGES[page]!=ctx['surface']: raise ValueError(f"{WG_PAGE_NAMES[page]} is not arranged from here")
 return page
def _wg_multi(c):
 if hub_mode(c)!='multi': raise ValueError('Sharing widgets and setting them for others is for a hub for more than one person (Settings, Teamwork, Hub mode)')

# ---- the hub-wide settings (owners, multi-user hubs) ------------------------------------------------------------------------------------------
def _wg_settings(c):
 r=c.execute('SELECT data FROM widget_settings WHERE id=1').fetchone()
 try: saved=json.loads(r[0]) if r else {}
 except (TypeError,ValueError): saved={}
 if not isinstance(saved,dict): saved={}
 out=dict(default_layouts={},group_layouts={},locked=[],members_build=True,member_sources=None)
 for k in WG_SETTING_KEYS:
  if k in saved: out[k]=saved[k]
 if not isinstance(out['default_layouts'],dict): out['default_layouts']={}
 if not isinstance(out['group_layouts'],dict): out['group_layouts']={}
 if not isinstance(out['locked'],list): out['locked']=[]
 out['members_build']=out['members_build'] is not False
 if out['member_sources'] is not None and not isinstance(out['member_sources'],list): out['member_sources']=None
 return out
def _wg_settings_save(c,s):
 data=json.dumps({k:s[k] for k in WG_SETTING_KEYS})
 c.execute('INSERT INTO widget_settings(id,data) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(data,))
def _wg_locked(c,ctx,s):
 """Locked ids that bind this viewer: only on a multi-user hub, and never an owner."""
 return [] if ctx['mode']!='multi' or ctx['owner'] else [i for i in s['locked'] if isinstance(i,str)]
def _wg_member_sources(s):
 every=[k for k,v in WG_SOURCES.items() if v['me_op']]
 return every if s['member_sources'] is None else [k for k in every if k in s['member_sources']]

# ---- which sources a viewer may build on and read -------------------------------------------------------------------------------------------
def _wg_source_why(ctx,s,source):
 """'' when this viewer may read this source where they are, else why not."""
 src=WG_SOURCES.get(source)
 if not src: return 'This widget reads something this hub no longer offers'
 if ctx['surface']=='me':
  if not src['me_op']: return f"{src['label']} is read in the portal, not on your own page"
  if source not in _wg_member_sources(s): return f"The hub's owners do not offer {src['label'].lower()} on people's own pages"
  return ''
 if src['any_key'] or admin_may(ctx['role'],src['op']): return ''
 return f"Your admin role does not read {src['label'].lower()}"
def _wg_sources(ctx,s):
 out=[]
 for k,src in WG_SOURCES.items():
  if _wg_source_why(ctx,s,k): continue
  out.append(dict(id=k,label=src['label'],text=src['text'],op=src['me_op'] if ctx['surface']=='me' else src['op'],filters=list(src['filters']),
   displays=list(src['displays']),needs=list(src['needs']),columns=[dict(id=i,label=l) for i,l in src['columns']],by=src['by'],days=src['days']))
 return out
def _wg_may_build(ctx,s): return ctx['mode']!='multi' or ctx['role']=='owner' or s['members_build']

# ---- checking a widget -----------------------------------------------------------------------------------------------------------------------
def _wg_bad_chars(text,newlines=False):
 return any((ord(ch)<32 and not (newlines and ch in '\n\t')) or ord(ch)==127 for ch in text)
def _wg_line(v,name,most,need=False):
 if v is None: v=''
 if not isinstance(v,str): raise ValueError(f'{name} must be text')
 v=' '.join(v.split())
 if need and not v: raise ValueError(f'A widget needs a {name}')
 if len(v)>most: raise ValueError(f'{name[0].upper()+name[1:]} is longer than {most} characters')
 return v
def _wg_int(v,name,low,high):
 if isinstance(v,bool) or not isinstance(v,(int,float)) or int(v)!=v: raise ValueError(f'{name} must be a whole number')
 v=int(v)
 if not low<=v<=high: raise ValueError(f'{name[0].upper()+name[1:]} must be from {low} to {high}')
 return v
def _wg_filter(k,v):
 if k=='days': return _wg_int(v,'days',1,WG_DAYS_MAX)
 if k=='path':
  if not isinstance(v,str): raise ValueError('The file path must be text')
  v=v.strip()
  if not v or len(v)>300 or v.startswith('/') or '\\' in v or _wg_bad_chars(v) or '..' in v.split('/'): raise ValueError("The file path is a project's own path, such as docs/notes.md")
  return v
 return _wg_line(v,WG_FILTERS[k],120 if k!='words' else 100)
def _wg_url(u):
 if not isinstance(u,str): raise ValueError('A link must be an https:// address')
 u=u.strip()
 parts=urlsplit(u) if u and len(u)<=WG_URL_MAX and not _wg_bad_chars(u) and not any(ch.isspace() for ch in u) else None
 if not parts or parts.scheme!='https' or not parts.hostname or '@' in parts.netloc: raise ValueError(f'A link must be an https:// address of up to {WG_URL_MAX} characters')
 return u
def _wg_spec(spec):
 """A widget's settings as the hub keeps them, or ValueError saying what is wrong."""
 if not isinstance(spec,dict): raise ValueError('spec must be an object')
 try: raw=json.dumps(spec)
 except (TypeError,ValueError): raise ValueError('spec must be plain JSON')
 if len(raw)>WG_SPEC_MAX: raise ValueError(f'A widget is kept in up to {WG_SPEC_MAX} characters')
 bad=sorted(set(spec)-WG_KEYS)
 if bad: raise ValueError(f'Unknown widget setting {bad[0]}')
 kind=spec.get('kind') or 'data'
 if kind not in WG_KINDS: raise ValueError('kind must be data, links or note')
 size=spec.get('size') or 'small'
 if size not in WG_SIZES: raise ValueError('size must be small or wide')
 out=dict(kind=kind,title=_wg_line(spec.get('title'),'title',WG_TITLE_MAX,True),size=size)
 if kind=='data':
  source=spec.get('source')
  if source not in WG_SOURCES: raise ValueError('Choose what the widget shows: '+', '.join(WG_SOURCES))
  src=WG_SOURCES[source]; given=spec.get('filters') or {}
  if not isinstance(given,dict): raise ValueError('filters must be an object')
  extra=sorted(set(given)-set(src['filters']))
  if extra: raise ValueError(f"{src['label']} takes no {WG_FILTERS.get(extra[0],extra[0])} filter")
  filters={k:_wg_filter(k,v) for k,v in given.items() if v not in (None,'')}
  filters={k:v for k,v in filters.items() if v!=''}
  for k in src['needs']:
   if not filters.get(k): raise ValueError(f"{src['label']} needs a {WG_FILTERS[k]}")
  display=spec.get('display') or src['displays'][0]
  if display not in src['displays']: raise ValueError(f"{src['label']} shows as {', '.join(src['displays'])}")
  refresh=_wg_int(spec.get('refresh',0),'refresh',0,WG_REFRESH_MAX)
  if refresh and refresh<WG_REFRESH_MIN: raise ValueError(f'A widget refreshes every {WG_REFRESH_MIN} seconds at most often, or never (0)')
  out.update(source=source,filters=filters,display=display,refresh=refresh,rows=_wg_int(spec.get('rows',5),'rows',1,WG_ROWS_MAX))
  cols=[k for k,_ in src['columns']]
  where=spec.get('where') or []
  if not isinstance(where,list) or len(where)>WG_WHERE_MAX: raise ValueError(f'A widget keeps rows by up to {WG_WHERE_MAX} conditions')
  keep=[]
  for w in where:
   if not isinstance(w,dict) or set(w)-{'column','how','value'}: raise ValueError('Each condition is a column, how and a value')
   if w.get('column') not in cols: raise ValueError(f"{src['label']} has no column {str(w.get('column'))[:40]}" if cols else f"{src['label']} has no columns to keep rows by")
   how=w.get('how') or 'has'
   if how not in WG_HOWS: raise ValueError('how is has (contains), is, not (is not) or lacks (does not contain)')
   keep.append(dict(column=w['column'],how=how,value=_wg_line(w.get('value'),'value to look for',WG_VALUE_MAX,True)))
  if keep: out['where']=keep
  if display=='chart':
   chart=spec.get('chart') or 'bars'
   if chart not in WG_CHARTS: raise ValueError('A chart is bars, line or donut')
   by=spec.get('by') or ('day' if chart=='line' else src['by'])
   can=[k for k in cols if k not in WG_TIME_COLUMNS]+(['day'] if src['days'] else [])
   if by not in can: raise ValueError(f"{src['label']} counts by {', '.join(can)}")
   if chart=='line' and by!='day': raise ValueError('A line chart counts by day')
   if chart=='donut' and by=='day': raise ValueError('A donut counts by a column, not by day')
   out.update(chart=chart,by=by)
 elif kind=='links':
  links=spec.get('links')
  if not isinstance(links,list) or not 1<=len(links)<=WG_LINKS_MAX: raise ValueError(f'A links widget holds 1 to {WG_LINKS_MAX} links')
  out['links']=[]
  for link in links:
   if not isinstance(link,dict) or set(link)-{'label','url'}: raise ValueError('Each link is a label and a url')
   url=_wg_url(link.get('url'))
   out['links'].append(dict(label=_wg_line(link.get('label'),'link label',WG_LABEL_MAX) or urlsplit(url).hostname,url=url))
 else:
  text=spec.get('text')
  if not isinstance(text,str) or not text.strip(): raise ValueError('A note needs some text')
  text=text.replace('\r\n','\n').strip()
  if len(text)>WG_NOTE_MAX: raise ValueError(f'A note holds up to {WG_NOTE_MAX} characters')
  if _wg_bad_chars(text,newlines=True): raise ValueError('A note is plain text')
  out['text']=text
 return out

# ---- widgets and layouts -------------------------------------------------------------------------------------------------------------------
def _wg_load(r):
 try: spec=json.loads(r['spec'])
 except (TypeError,ValueError): spec={}
 return dict(id=r['id'],owner=r['owner'],spec=spec if isinstance(spec,dict) else {},shared=bool(r['shared']),created=r['created'],updated=r['updated'])
def _wg_plugins(c,ctx=None):
 """1.100.0: the widgets of plugins that are on (hubstore/plugins.py), for this viewer when ctx is given. Nobody saves, deletes or shares them."""
 from hubstore.plugins import plugin_widget_rows
 return plugin_widget_rows(c,ctx)
def _wg_visible(c,ctx):
 """The widgets this viewer may place: their own, on a multi-user hub the shared ones, and (1.100.0) those of plugins that are on."""
 if ctx['mode']=='multi': rows=c.execute('SELECT * FROM widget_defs WHERE owner=? OR shared=1 ORDER BY created',(ctx['person'],))
 else: rows=c.execute('SELECT * FROM widget_defs WHERE owner=? ORDER BY created',(ctx['person'],))
 return [_wg_load(r) for r in rows]+_wg_plugins(c,ctx)
def _wg_known(c,ctx,page,shared_only=False):
 ids=[i for i,_,_ in WG_DEFAULTS[page]]
 if shared_only: ids+=[r[0] for r in c.execute('SELECT id FROM widget_defs WHERE shared=1 ORDER BY created')]+[w['id'] for w in _wg_plugins(c)]
 else: ids+=[w['id'] for w in _wg_visible(c,ctx)]
 return ids
def _wg_hidden(page,hidden,strict=True):
 """The parts of built-in panels taken off ({panel: [parts]}): only panels of this page that have parts, and never every part of one."""
 if hidden is None: hidden={}
 if not isinstance(hidden,dict) or len(hidden)>len(WG_PARTS):
  if strict: raise ValueError('hidden must be an object: {panel: [its parts taken off]}')
  return {}
 out={}; here={i for i,_,_ in WG_DEFAULTS[page]}
 for i,parts in hidden.items():
  names=[k for k,_ in WG_PARTS.get(i,())]
  ok=i in here and names and isinstance(parts,list) and all(isinstance(x,str) and x in names for x in parts)
  if not ok:
   if strict: raise ValueError(f"{_wg_part_title(i)} has no such parts to take off on {WG_PAGE_NAMES[page]}" if i in WG_PARTS else f"{str(i)[:40]} has no parts to take off")
   continue
  parts=[x for x in names if x in parts]
  if len(parts)>=len(names):
   if strict: raise ValueError(f'Keep at least one part of {_wg_part_title(i)}, or take it off the page')
   continue
  if parts: out[i]=parts
 return out
def _wg_part_title(i):
 for page in WG_DEFAULTS.values():
  for d,t,_ in page:
   if d==i: return t
 return i
def _wg_layout_check(c,ctx,page,layout,known,locked=()):
 """A layout someone sends ({order, size, removed, hidden}), kept to the ids they may place on this page."""
 if not isinstance(layout,dict): raise ValueError('layout must be an object')
 bad=sorted(set(layout)-{'order','size','removed','hidden'})
 if bad: raise ValueError(f'Unknown layout setting {bad[0]}')
 order=layout.get('order') or []; removed=layout.get('removed') or []; size=layout.get('size') or {}
 for name,v in (('order',order),('removed',removed)):
  if not isinstance(v,list) or len(v)>WG_LAYOUT_MAX or not all(isinstance(i,str) for i in v): raise ValueError(f'{name} must be a list of up to {WG_LAYOUT_MAX} widget ids')
 if not isinstance(size,dict) or len(size)>WG_LAYOUT_MAX: raise ValueError('size must be an object of widget ids')
 known=set(known); defaults={i for i,_,_ in WG_DEFAULTS[page]}
 for i in order+removed+list(size):
  if i not in known: raise ValueError(f'There is no widget {i[:40]} you may place on {WG_PAGE_NAMES[page]}')
 order=list(dict.fromkeys(order)); removed=[i for i in dict.fromkeys(removed) if i in defaults and i not in order]
 for i,s in size.items():
  if s not in WG_SIZES: raise ValueError('A widget is small or wide')
 for i in locked:
  if i in known and i not in order: raise ValueError(f"{_wg_title(c,i)} is locked by the hub's owners: it stays on the page")
 return dict(order=order,size={i:s for i,s in size.items() if i in order},removed=removed,hidden=_wg_hidden(page,layout.get('hidden')))
def _wg_title(c,wid):
 for page in WG_DEFAULTS.values():
  for i,t,_ in page:
   if i==wid: return t
 for w in _wg_plugins(c) if wid.startswith('p_') else ():
  if w['id']==wid: return w['spec'].get('title') or 'That widget'
 r=c.execute('SELECT spec FROM widget_defs WHERE id=?',(wid,)).fetchone()
 try: return json.loads(r[0]).get('title') or 'That widget'
 except (TypeError,ValueError,AttributeError): return 'That widget'
def _wg_groups_of(c,person):
 if not person: return []
 rows=c.execute('SELECT gm.grp,h.name FROM group_members gm JOIN hub_groups h ON h.id=gm.grp WHERE gm.user=?',(person,)).fetchall()
 return [r[0] for r in sorted(rows,key=lambda r:(str(r[1]).lower(),r[0]))]
def _wg_saved(c,person,page):
 r=c.execute('SELECT layout FROM widget_layouts WHERE person=? AND page=?',(person,page)).fetchone()
 try: v=json.loads(r[0]) if r else None
 except (TypeError,ValueError): v=None
 return v if isinstance(v,dict) else None
def _wg_resolve(c,ctx,page,s):
 """The layout this viewer sees on a page, and where it came from (yours, a group's, everyone's or the built-in one)."""
 lay,came=_wg_saved(c,ctx['person'],page),'yours'
 if lay is None and ctx['mode']=='multi':
  for g in _wg_groups_of(c,ctx['person']):
   v=(s['group_layouts'].get(g) or {}).get(page)
   if isinstance(v,dict): lay,came=v,'group'; break
  if lay is None and isinstance(s['default_layouts'].get(page),dict): lay,came=s['default_layouts'][page],'everyone'
 defaults=[i for i,_,_ in WG_DEFAULTS[page]]
 if lay is None: lay,came=dict(order=list(defaults)),'built-in'
 known=set(_wg_known(c,ctx,page))
 order=[i for i in dict.fromkeys(x for x in (lay.get('order') or []) if isinstance(x,str)) if i in known]
 removed=[i for i in dict.fromkeys(x for x in (lay.get('removed') or []) if isinstance(x,str)) if i in defaults and i not in order]
 for i in _wg_locked(c,ctx,s):
  if i in known and i not in order: order.append(i)
  if i in removed: removed.remove(i)
 for i in defaults:
  if i not in order and i not in removed: order.append(i)
 size=lay.get('size') if isinstance(lay.get('size'),dict) else {}
 return dict(order=order,size={i:v for i,v in size.items() if i in order and v in WG_SIZES},removed=removed,
  hidden=_wg_hidden(page,lay.get('hidden'),strict=False),came=came)
def _wg_view(c,ctx,w,s,names):
 why=_wg_source_why(ctx,s,w['spec'].get('source')) if w['spec'].get('kind','data')=='data' else ''
 by='the '+w['plugin_name']+' plugin' if w.get('plugin') else names.get(w['owner'],'A removed person') if w['owner'] else 'the hub account'
 return dict(id=w['id'],spec=w['spec'],mine=w['owner']==ctx['person'] and not w.get('plugin'),shared=w['shared'],by=by,plugin=w.get('plugin',''),
  usable=not why,why=why,updated=w['updated'])
def _wg_names(c): return {r[0]:r[1] for r in c.execute('SELECT id,name FROM users')}
def _wg_answer(c,ctx):
 s=_wg_settings(c); pages=_wg_pages(ctx); locked=set(_wg_locked(c,ctx,s)); everyone_locked=set(s['locked']) if ctx['mode']=='multi' else set()
 names=_wg_names(c); mine=c.execute('SELECT COUNT(*) FROM widget_defs WHERE owner=?',(ctx['person'],)).fetchone()[0]
 hub=ctx['owner'] and ctx['mode']=='multi' and ctx['surface']=='portal'
 out=dict(mode=ctx['mode'],surface=ctx['surface'],pages=[dict(id=p,name=WG_PAGE_NAMES[p]) for p in pages],
  may=dict(build=_wg_may_build(ctx,s),hub=hub,share=hub),count=dict(mine=mine,max=WG_PER_PERSON),
  sources=_wg_sources(ctx,s),displays=list(WG_DISPLAYS),charts=list(WG_CHARTS),hows=list(WG_HOWS),
  parts={i:[dict(id=k,title=t) for k,t in v] for i,v in WG_PARTS.items()},
  defaults={p:[dict(id=i,title=t,text=x,locked=i in locked,locked_for_others=i in everyone_locked,parts=[dict(id=k,title=n) for k,n in WG_PARTS.get(i,())])
   for i,t,x in WG_DEFAULTS[p]] for p in pages},
  layouts={p:_wg_resolve(c,ctx,p,s) for p in pages},
  widgets=[dict(_wg_view(c,ctx,w,s,names),locked=w['id'] in locked,locked_for_others=w['id'] in everyone_locked) for w in _wg_visible(c,ctx)])
 if hub: out['settings']=_wg_hub_view(c,s,names)
 return out
def _wg_hub_view(c,s,names):
 groups=[dict(id=r[0],name=r[1]) for r in c.execute('SELECT id,name FROM hub_groups')]
 groups.sort(key=lambda g:str(g['name']).lower())
 shared=[dict(id=w['id'],title=w['spec'].get('title',''),by=names.get(w['owner'],'A removed person') if w['owner'] else 'the hub account') for w in
  (_wg_load(r) for r in c.execute('SELECT * FROM widget_defs WHERE shared=1 ORDER BY created'))]
 shared+=[dict(id=w['id'],title=w['spec'].get('title',''),by='the '+w['plugin_name']+' plugin',plugin=w['plugin']) for w in _wg_plugins(c)]   # 1.100.0
 return dict(locked=list(s['locked']),members_build=s['members_build'],member_sources=_wg_member_sources(s),
  member_sources_all=s['member_sources'] is None,offerable=[dict(id=k,label=v['label']) for k,v in WG_SOURCES.items() if v['me_op']],
  default_layouts=s['default_layouts'],group_layouts=s['group_layouts'],groups=groups,shared=shared,pages=[dict(id=p,name=n) for p,n in WG_PAGE_NAMES.items()])

def _wg_get(ctx_of):
 with connect() as c: return _wg_answer(c,ctx_of(c))
def _wg_save(ctx_of,spec,id='',page=''):
 spec=_wg_spec(spec)
 with connect() as c: ctx=ctx_of(c)
 gate=secret_gate('memories',ctx['key'],{'text':spec['text']}) if spec['kind']=='note' else {}
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ctx=ctx_of(c); s=_wg_settings(c)
  if not _wg_may_build(ctx,s): raise Forbidden("The hub's owners have turned off building widgets for people: ask an owner")
  if spec['kind']=='data':
   why=_wg_source_why(ctx,s,spec['source'])
   if why: raise Forbidden(why)
  if page: _wg_page(ctx,page)
  now=time.time()
  if id:
   r=c.execute('SELECT owner FROM widget_defs WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
   if not r: raise ValueError('No such widget')
   if r[0]!=ctx['person']: raise Forbidden('Only the person who made a widget changes it')
   c.execute('UPDATE widget_defs SET spec=?,updated=? WHERE id=?',(json.dumps(spec),now,id))
  else:
   if c.execute('SELECT COUNT(*) FROM widget_defs WHERE owner=?',(ctx['person'],)).fetchone()[0]>=WG_PER_PERSON: raise ValueError(f'You keep up to {WG_PER_PERSON} widgets: delete one first')
   id='w_'+secrets.token_hex(6)
   c.execute('INSERT INTO widget_defs(id,owner,spec,shared,created,updated) VALUES(?,?,?,0,?,?)',(id,ctx['person'],json.dumps(spec),now,now))
   if page:   # straight onto the page it was built on, at the top
    lay=_wg_resolve(c,ctx,page,s); lay['order']=[id]+[i for i in lay['order'] if i!=id]; lay.pop('came',None)
    _wg_layout_store(c,ctx['person'],page,lay)
  out=dict(_wg_answer(c,ctx),id=id)
 return with_secrets(out,gate)
def _wg_layout_store(c,person,page,lay):
 c.execute('INSERT INTO widget_layouts(person,page,layout,updated) VALUES(?,?,?,?) ON CONFLICT(person,page) DO UPDATE SET layout=excluded.layout,updated=excluded.updated',
  (person,page,json.dumps(dict(order=lay['order'],size=lay['size'],removed=lay['removed'],hidden=lay.get('hidden') or {})),time.time()))
def _wg_forget(c,wid):
 """A deleted widget leaves the hub-wide layouts and locks (people's own layouts drop it when they are read)."""
 s=_wg_settings(c); changed=False
 if wid in s['locked']: s['locked']=[i for i in s['locked'] if i!=wid]; changed=True
 for lays in [s['default_layouts']]+[g for g in s['group_layouts'].values() if isinstance(g,dict)]:
  for lay in lays.values():
   if isinstance(lay,dict) and wid in (lay.get('order') or []):
    lay['order']=[i for i in lay['order'] if i!=wid]; changed=True
    if isinstance(lay.get('size'),dict): lay['size'].pop(wid,None)
 if changed: _wg_settings_save(c,s)
def _wg_delete(ctx_of,id,undo=False):
 if not isinstance(undo,bool): raise ValueError('undo must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ctx=ctx_of(c)
  r=c.execute('SELECT owner,spec FROM widget_defs WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
  if not r: raise ValueError('No such widget')
  if r[0]!=ctx['person']: raise Forbidden('Only the person who made a widget deletes it')
  token=undo_keep(c,'widget',_wg_title(c,id),_wg_snapshot(c,id),person=ctx['person'],who=ctx['key']) if undo else ''   # 1.214.0: the portal's Undo
  c.execute('DELETE FROM widget_defs WHERE id=?',(id,)); _wg_forget(c,id)
  return dict(_wg_answer(c,ctx),deleted=True,id=id,**({'undo':token} if token else {}))
# ---- Undo of a delete (hub 1.214.0, hubstore/undo.py) ----
def _wg_places(lay,wid):
 """Where a widget sits in one layout: its place in the order and its size, or None when it is not there."""
 order=lay.get('order') if isinstance(lay,dict) else None
 if not isinstance(order,list) or wid not in order: return None
 size=lay.get('size') if isinstance(lay.get('size'),dict) else {}
 return dict(at=order.index(wid),size=size.get(wid))
def _wg_snapshot(c,wid):
 """What deleting a widget takes away: its row, its lock and place in the hub-wide layouts, and its place on each person's own pages."""
 s=_wg_settings(c)
 hub=[dict(group=g,page=p,**pl) for g,lays in [('',s['default_layouts'])]+[(g,v) for g,v in s['group_layouts'].items() if isinstance(v,dict)]
      for p,lay in lays.items() for pl in [_wg_places(lay,wid)] if pl]
 own=[]
 for r in c.execute('SELECT person,page,layout FROM widget_layouts').fetchall():
  try: lay=json.loads(r['layout'])
  except (TypeError,ValueError): continue
  pl=_wg_places(lay,wid)
  if pl: own.append(dict(person=r['person'],page=r['page'],**pl))
 return dict(row=dict(c.execute('SELECT * FROM widget_defs WHERE id=?',(wid,)).fetchone()),locked=wid in s['locked'],hub=hub,own=own)
def _wg_place(lay,wid,pl):
 """Put a widget back into a layout at the place it had, unless the layout has it. True when the layout changed."""
 order=lay.get('order')
 if not isinstance(order,list) or wid in order: return False
 order.insert(max(0,min(int(pl.get('at') or 0),len(order))),wid)
 if pl.get('size') in WG_SIZES:
  if not isinstance(lay.get('size'),dict): lay['size']={}
  lay['size'][wid]=pl['size']
 return True
def _wg_restore(c,p,ctx,row):
 """The widget as it was: the same id, text, sharing and dates, locked again when it was, and back at its place on every page that still
 has the layout it was on (a page someone arranged again meanwhile gets it back at the same place in the order)."""
 r=p['row']; wid=r['id']
 if c.execute('SELECT 1 FROM widget_defs WHERE id=?',(wid,)).fetchone(): raise ValueError('it is already back')
 if c.execute('SELECT COUNT(*) FROM widget_defs WHERE owner=?',(r['owner'],)).fetchone()[0]>=WG_PER_PERSON: raise ValueError(f'you keep up to {WG_PER_PERSON} widgets: delete one first')
 c.execute('INSERT INTO widget_defs(id,owner,spec,shared,created,updated) VALUES(?,?,?,?,?,?)',(wid,r['owner'],r['spec'],r['shared'],r['created'],r['updated']))
 s=_wg_settings(c); changed=False
 if p.get('locked') and wid not in s['locked']: s['locked'].append(wid); changed=True
 for h in p.get('hub') or []:
  lays=s['default_layouts'] if not h.get('group') else s['group_layouts'].get(h['group'])
  lay=lays.get(h.get('page')) if isinstance(lays,dict) else None
  if isinstance(lay,dict) and _wg_place(lay,wid,h): changed=True
 if changed: _wg_settings_save(c,s)
 for o in p.get('own') or []:
  saved=c.execute('SELECT layout,updated FROM widget_layouts WHERE person=? AND page=?',(o.get('person') or '',o.get('page') or '')).fetchone()
  try: lay=json.loads(saved['layout']) if saved else None
  except (TypeError,ValueError): lay=None
  if isinstance(lay,dict) and _wg_place(lay,wid,o):   # the date stays: putting a widget back is not arranging the page
   c.execute('UPDATE widget_layouts SET layout=? WHERE person=? AND page=?',(json.dumps(lay),o['person'],o['page']))
undo_kind('widget',_wg_restore,owner=False,noun=('widget','widgets'))
def _wg_layout_set(ctx_of,page,layout):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ctx=ctx_of(c); _wg_page(ctx,page); s=_wg_settings(c)
  lay=_wg_layout_check(c,ctx,page,layout,_wg_known(c,ctx,page),_wg_locked(c,ctx,s))
  _wg_layout_store(c,ctx['person'],page,lay)
  return _wg_answer(c,ctx)
def _wg_layout_reset(ctx_of,page):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ctx=ctx_of(c); _wg_page(ctx,page)
  c.execute('DELETE FROM widget_layouts WHERE person=? AND page=?',(ctx['person'],page))
  return _wg_answer(c,ctx)

# ---- the portal's operations (server.py passes _actor: None is the hub's own account) ---------------------------------------------------------
def widgets_get(_actor=None):
 """Admin (portal): your widgets for Projects and Status: the layout of each page (yours, or the one the hub's owners set for your group or
 for everyone, or the built-in one), the built-in widgets, the widgets you may place (yours and, on a multi-user hub, the shared ones, each
 with whether you may read what it shows), the sources you may build on and, for owners on a multi-user hub, the hub-wide widget settings."""
 return _wg_get(lambda c:_wg_portal(c,_actor))
def widget_save(spec: dict,id: str='',page: str='',_actor=None):
 """Admin (portal): build a widget (no id) or change one of yours. spec: kind (data, links or note), title, size (small or wide); for data a
 source, its filters, display, refresh (seconds, 0 for never, else 30 to 3600) and rows, and (1.97.0) where: up to 3 {column, how (has,
 is, not or lacks), value} on the source's columns, and for display chart: chart (bars, line or donut) and by (day or a column); for links
 up to 20 {label, url} with https addresses; for a note its text (the hub's secret checks read it). page (projects or status): put a new widget at the top of that page. You
 build only on what you may read; on a multi-user hub the owners may turn building off for everyone but owners."""
 return _wg_save(lambda c:_wg_portal(c,_actor),spec,id,page)
def widget_delete(id: str,undo: bool=False,_actor=None):
 """Admin (portal): delete one of your widgets. It leaves every page it was on, and the hub-wide layouts and locks. undo (hub 1.214.0):
 keep it for an hour and answer with `undo`, the value undo_restore takes to bring it back where it was."""
 return _wg_delete(lambda c:_wg_portal(c,_actor),id,undo)
def widget_layout_set(page: str,layout: dict,_actor=None):
 """Admin (portal): arrange your own page (projects or status): layout {order: the widgets shown, top first; size: {id: small or wide};
 removed: the built-in widgets you took off; hidden (1.97.0): {panel: [parts]}, the tiles of Right now you took off, one at least kept}. A
 widget the hub's owners locked stays on (owners themselves may take it off)."""
 return _wg_layout_set(lambda c:_wg_portal(c,_actor),page,layout)
def widget_layout_reset(page: str,_actor=None):
 """Admin (portal): forget your own layout of a page: it shows the one the hub's owners set for your group or everyone, or the built-in one."""
 return _wg_layout_reset(lambda c:_wg_portal(c,_actor),page)
def widget_share(id: str,shared: bool=True,_actor=None):
 """Admin (portal), owners, multi-user hubs: share one of your widgets with everyone (they may put it on their pages; each reads it with their
 own rights), or stop sharing a widget (any shared one). A widget no longer shared leaves the hub-wide layouts and locks."""
 _owner_actor(_actor)
 if not isinstance(shared,bool): raise ValueError('shared must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _wg_multi(c); ctx=_wg_portal(c,_actor)
  r=c.execute('SELECT owner FROM widget_defs WHERE id=?',(id,)).fetchone() if isinstance(id,str) else None
  if not r: raise ValueError('No such widget')
  if shared and r[0]!=ctx['person']: raise Forbidden('Share your own widgets: this one is someone else\'s')
  c.execute('UPDATE widget_defs SET shared=?,updated=? WHERE id=?',(1 if shared else 0,time.time(),id))
  if not shared: _wg_forget(c,id)
  return dict(_wg_answer(c,ctx),id=id,shared=shared)
def widgets_hub_set(locked: list | None=None,members_build: bool | None=None,member_sources: list | str | None=None,page: str='',group: str='',
                    layout: dict | None=None,clear: bool=False,_actor=None):
 """Admin (portal), owners, multi-user hubs: the widget settings for everyone. locked: built-in or shared widgets nobody but an owner takes
 off. members_build: whether people (and admins who are not owners) build their own widgets. member_sources: what people may build on on
 their own page ('all', or a list of source ids). page with layout: the layout people start with on that page (projects, status or me), for
 everyone or, with group, for that group's members; only built-in and shared widgets go in it (the rest are left out and listed in
 left_out). page with clear true: forget that layout. Someone's own layout always wins."""
 _owner_actor(_actor)
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _wg_multi(c); ctx=_wg_portal(c,_actor); s=_wg_settings(c); left_out=[]
  shared_ids=[r[0] for r in c.execute('SELECT id FROM widget_defs WHERE shared=1')]+[w['id'] for w in _wg_plugins(c)]   # 1.100.0: plugin widgets lock like shared ones
  if locked is not None:
   if not isinstance(locked,list) or len(locked)>WG_LAYOUT_MAX or not all(isinstance(i,str) for i in locked): raise ValueError(f'locked is a list of up to {WG_LAYOUT_MAX} widget ids')
   for i in locked:
    if i not in WG_DEFAULT_IDS and i not in shared_ids: raise ValueError(f'Lock built-in, shared or plugin widgets: {i[:40]} is none of them')
   s['locked']=list(dict.fromkeys(locked))
  if members_build is not None:
   if not isinstance(members_build,bool): raise ValueError('members_build must be true or false')
   s['members_build']=members_build
  if member_sources is not None:
   if member_sources=='all': s['member_sources']=None
   else:
    offer=[k for k,v in WG_SOURCES.items() if v['me_op']]
    if not isinstance(member_sources,list) or not all(isinstance(i,str) for i in member_sources): raise ValueError("member_sources is 'all' or a list of source ids")
    for i in member_sources:
     if i not in offer: raise ValueError(f"{i[:40]} is not offered on people's own pages: choose from {', '.join(offer)}")
    s['member_sources']=list(dict.fromkeys(member_sources))
  if page:
   if page not in WG_PAGES: raise ValueError(f"page must be one of {', '.join(WG_PAGES)}")
   if group:
    if not isinstance(group,str) or not c.execute('SELECT 1 FROM hub_groups WHERE id=?',(group,)).fetchone(): raise ValueError('No such group')
    target=s['group_layouts'].setdefault(group,{})
   else: target=s['default_layouts']
   if clear: target.pop(page,None)
   else:
    if not isinstance(layout,dict): raise ValueError('Send the layout to start people with, or clear true')
    known=_wg_known(c,ctx,page,shared_only=True)
    given=dict(layout); order=given.get('order') or []
    if isinstance(order,list):
     left_out=[i for i in order if isinstance(i,str) and i not in known]
     given['order']=[i for i in order if i not in left_out]
    if isinstance(given.get('size'),dict): given['size']={i:v for i,v in given['size'].items() if i not in left_out}
    target[page]=_wg_layout_check(c,ctx,page,given,known)
   if group and not s['group_layouts'][group]: s['group_layouts'].pop(group,None)
  _wg_settings_save(c,s)
  return dict(_wg_answer(c,ctx),left_out=left_out)

# ---- a person's own page (hubweb/sso_ops.py me_widgets_*; the hub fills device_id with their portal key) ------------------------------------
def me_widgets_get_of(device_id):
 return _wg_get(lambda c:_wg_person(c,device_id))
def me_widget_save_of(device_id,spec,id='',page=''):
 return _wg_save(lambda c:_wg_person(c,device_id),spec,id,page)
def me_widget_delete_of(device_id,id,undo=False):
 return _wg_delete(lambda c:_wg_person(c,device_id),id,undo)
def me_widget_layout_set_of(device_id,page,layout):
 return _wg_layout_set(lambda c:_wg_person(c,device_id),page,layout)
def me_widget_layout_reset_of(device_id,page):
 return _wg_layout_reset(lambda c:_wg_person(c,device_id),page)
