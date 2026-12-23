"""Pages of widgets people make (hub 1.244.0; docs/widgets.md, "Your own pages"): beside Home, Status and their own page a person keeps more
pages, each with a name and an icon, reached by tabs over Home (static/js/widget-pages.js). hubstore/widgets.py does everything a page needs once
it is there (its layout, its widgets, arranging it); this module makes, names, copies, orders, shares and removes them.

- A page (widget_pages) is its maker's; person '' is the hub's own account. Its id starts with d_, and its layout is a row of widget_layouts like
  every other page's, so an older hub after a rollback starts as before and leaves them alone.
- Start from a ready-made page (WP_READY) or an empty one. A ready-made page is ordinary widgets, made for this person, and only those whose
  source they may read; one about a project asks which.
- A copy (like) of a page takes copies of your own widgets, so changing the copy leaves the first page alone; shared ones are the same widget.
- Tabs (widget_page_tabs): each person's order, and the shared pages they took off their tabs.
- Removing a page also deletes the widgets of yours that are on no other page of yours and shared with nobody, all of it with Undo.
- On a hub for more than one person an owner shares a page with everyone or some groups. Each sees it as the owner has it until they arrange it for
  themselves (their own layout, as with the start layouts). Only shared, built-in and plugin widgets come along (the owner may share the page's own
  with it), and each still reads with the viewer's rights. No lock binds a page made here.
- Limits: WP_MAX pages a person, WG_PAGE_MAX widgets a page, and the page reads only the widgets of the page that is open."""
import json, secrets, time
from hubstore.db import connect
from hubstore.policy import Forbidden
from hubstore.admins import _owner_actor
from hubstore.undo import undo_keep, undo_kind, undo_put, undo_rows
from hubstore import widgets as _wg

WP_MAX=12; WP_NAME_MAX=40; WP_GROUPS_MAX=50; WP_TABS_MAX=200
WP_ICONS=('page','chart','coin','board','check','alert','clock','device','person','star','bolt','folder')
def _wp_one(title,source,display,x,w,h=0,**more):
 return dict(spec=dict(kind='data',title=title,size='wide' if w>6 else 'small',source=source,filters=more.pop('filters',{}),display=display,refresh=more.pop('refresh',300),rows=more.pop('rows',5),**more),x=x,w=w,h=h)
WP_READY=(
 dict(id='week',name='This week',icon='clock',text='What waits for you, what your agents do, and what the last seven days brought',project=False,widgets=(
  _wp_one('Needs me','waiting','list',0,4,refresh=60),
  _wp_one('Tasks that need me','board','list',4,4,where=[dict(column='where',how='is',value='needs you')],refresh=60),
  _wp_one('Agents at work','agents','list',8,4,refresh=60,where=[dict(column='state',how='not',value='stopped')]),
  _wp_one('Saves per day','saves','bars',0,6,filters=dict(days=7)),
  _wp_one('Cost this week','cost','number',6,3,filters=dict(days=7),measure='cost'),
  _wp_one('Failed calls this week','audit','number',9,3,filters=dict(days=7),where=[dict(column='outcome',how='is',value='failed')],limits=dict(warn=10,bad=50,way='up')),
  _wp_one('My projects by last save','projects','table',0,12,rows=8))),
 dict(id='costs',name='Costs',icon='coin',text='What the work cost and which projects, agents and models it went to',project=False,widgets=(
  _wp_one('Last 7 days','cost','number',0,4,filters=dict(days=7),measure='cost'),
  _wp_one('Last 30 days','cost','number',4,4,filters=dict(days=30),measure='cost'),
  _wp_one('Tokens, last 30 days','cost','number',8,4,filters=dict(days=30),measure='tokens'),
  _wp_one('Cost per day','cost','bars',0,12,filters=dict(days=30),measure='cost'),
  _wp_one('Cost by project','cost','chart',0,6,filters=dict(days=30),measure='cost',chart='bars',by='project'),
  _wp_one('Cost by agent','cost','chart',6,6,filters=dict(days=30),measure='cost',chart='bars',by='agent'),
  _wp_one('Tokens by model','cost','chart',0,6,filters=dict(days=30),measure='tokens',chart='donut',by='model'))),
 dict(id='project',name='One project at a glance',icon='folder',text='One project: its open tasks, saves, cost, deploy and state',project=True,widgets=(
  _wp_one('Open tasks','board','list',0,6,filters=dict(project='@this'),rows=8,refresh=60),
  _wp_one('Waiting for a yes','waiting','list',6,6,filters=dict(project='@this'),refresh=60),
  _wp_one('Saves per day','saves','bars',0,6,filters=dict(project='@this',days=14)),
  _wp_one('Cost per day','cost','bars',6,6,filters=dict(project='@this',days=14),measure='cost'),
  _wp_one('Is it live','deploy','text',0,6,filters=dict(project='@this')),
  _wp_one('Agents on it','agents','list',6,6,filters=dict(project='@this'),refresh=60))),
 dict(id='machines',name='Agents and computers',icon='device',text='Who is working, which computers are online, and the quick tasks they were sent',project=False,widgets=(
  _wp_one('Agents at work','agents','table',0,12,refresh=60,rows=10,where=[dict(column='state',how='not',value='stopped')]),
  _wp_one('Computers','computers','number',0,4,refresh=60),
  _wp_one('Quiet computers','computers','table',4,8,where=[dict(column='now',how='is',value='offline')]),
  _wp_one('Quick tasks','handoffs','list',0,12,rows=8,refresh=60))))
WP_BY={r['id']:r for r in WP_READY}
with connect() as c:
 c.executescript('''
 CREATE TABLE IF NOT EXISTS widget_pages(id TEXT PRIMARY KEY,owner TEXT NOT NULL,name TEXT NOT NULL,icon TEXT NOT NULL DEFAULT '',everyone INTEGER NOT NULL DEFAULT 0,
  grps TEXT NOT NULL DEFAULT '[]',created REAL NOT NULL,updated REAL NOT NULL);
 CREATE INDEX IF NOT EXISTS widget_pages_owner ON widget_pages(owner);
 CREATE TABLE IF NOT EXISTS widget_page_tabs(person TEXT PRIMARY KEY,data TEXT NOT NULL,updated REAL NOT NULL);
 ''')

# ---- which pages someone sees ------------------------------------------------------------------------------------------------------------
def _wp_list(text):
 try: v=json.loads(text or '[]')
 except ValueError: v=[]
 return [x for x in v if isinstance(x,str)] if isinstance(v,list) else []
def _wp_seen(c,ctx):
 """The pages this viewer has: their own, and on a hub for more than one person those shared with everyone or a group of theirs."""
 rows=[dict(r) for r in c.execute('SELECT * FROM widget_pages WHERE owner=? ORDER BY created,id',(ctx['person'],))]
 if ctx['mode']=='multi':
  mine=set(_wg._wg_groups_of(c,ctx['person']))
  rows+=[dict(r) for r in c.execute("SELECT * FROM widget_pages WHERE owner!=? AND (everyone=1 OR grps!='[]') ORDER BY created,id",(ctx['person'],)) if r['everyone'] or ctx['owner'] or mine&set(_wp_list(r['grps']))]   # an owner sees every shared page, to stop sharing it
 return rows
def wp_row(c,ctx,id):
 r=next((r for r in _wp_seen(c,ctx) if r['id']==id),None)
 if not r: raise ValueError('That page is not there any more: it was removed, or is no longer shared with you')
 return r
def wp_layout(c,ctx,id):
 """The layout of a page its viewer has not arranged: as its owner has it (hubstore/widgets.py _wg_resolve keeps what the viewer may place)."""
 r=c.execute('SELECT owner FROM widget_pages WHERE id=?',(id,)).fetchone()
 if not r or r[0]==ctx['person']: return dict(order=[]),'yours'
 return _wg._wg_saved(c,r[0],id) or dict(order=[]),'shared'
def _wp_tabs(c,person):
 r=c.execute('SELECT data FROM widget_page_tabs WHERE person=?',(person,)).fetchone()
 try: v=json.loads(r[0]) if r else {}
 except ValueError: v={}
 v=v if isinstance(v,dict) else {}
 return {k:[x for x in v.get(k) or [] if isinstance(x,str)] if isinstance(v.get(k),list) else [] for k in ('order','off')}
def _wp_kept(c,r,ids):
 """The widgets on a page that only its owner sees when it is shared."""
 return [i for i in ids if i.startswith('w_') and not c.execute('SELECT 1 FROM widget_defs WHERE id=? AND shared=1',(i,)).fetchone()]
def wp_answer(c,ctx,s,names):
 """What widgets_get says about pages: boards (in the order of this person's tabs), the ready-made ones they may start from, and the limits."""
 tabs=_wp_tabs(c,ctx['person']); at={x:i for i,x in enumerate(tabs['order'])}; rows=_wp_seen(c,ctx); boards=[]
 rows.sort(key=lambda r:at.get(r['id'],len(at)))   # a page not placed yet comes last, in the order they were made
 for r in rows:
  mine=r['owner']==ctx['person']; shared=ctx['mode']=='multi' and bool(r['everyone'] or r['grps']!='[]')
  one=dict(id=r['id'],name=_wg._sound(r['name']),icon=r['icon'],mine=mine,off=r['id'] in tabs['off'] and not mine,shared=shared,by='' if mine else names.get(r['owner'],'A removed person') if r['owner'] else 'the hub account')
  if ctx['owner'] and ctx['mode']=='multi':
   one.update(everyone=bool(r['everyone']),groups=_wp_list(r['grps']))
   if mine: one['only_you']=len(_wp_kept(c,r,(_wg._wg_saved(c,r['owner'],r['id']) or {}).get('order') or []))
  boards.append(one)
 ready=[]
 if _wg._wg_may_build(ctx,s):
  for p in WP_READY:
   n=sum(1 for w in p['widgets'] if not _wg._wg_source_why(ctx,s,w['spec']['source']))
   if n>=2: ready.append(dict(id=p['id'],name=p['name'],icon=p['icon'],text=p['text'],project=p['project'],widgets=n))
 out=dict(boards=boards,ready_pages=ready,page_max=dict(pages=WP_MAX,widgets=_wg.WG_PAGE_MAX,name=WP_NAME_MAX),icons=list(WP_ICONS))
 if ctx['owner'] and ctx['mode']=='multi' and ctx['surface']=='portal': out['page_groups']=sorted((dict(id=r[0],name=r[1]) for r in c.execute('SELECT id,name FROM hub_groups')),key=lambda g:str(g['name']).lower())
 return out

# ---- making, naming, copying -------------------------------------------------------------------------------------------------------------
def _wp_name(v):
 v=_wg._wg_line(v,'name',WP_NAME_MAX)
 if not v: raise ValueError('A page needs a name')
 return v
def _wp_icon(v):
 if v and v not in WP_ICONS: raise ValueError('The icon is one of '+', '.join(WP_ICONS))
 return v or 'page'
def _wp_new_widgets(c,ctx,specs):
 """Widgets made for a page, within the person's limit; their ids, in order."""
 have=c.execute('SELECT COUNT(*) FROM widget_defs WHERE owner=?',(ctx['person'],)).fetchone()[0]
 if have+len(specs)>_wg.WG_PER_PERSON: raise ValueError(f'You keep up to {_wg.WG_PER_PERSON} widgets, and this page needs {len(specs)} new ones: delete some first')
 now=time.time(); out=[]
 for spec in specs:
  id='w_'+secrets.token_hex(6); c.execute('INSERT INTO widget_defs(id,owner,spec,shared,created,updated) VALUES(?,?,?,0,?,?)',(id,ctx['person'],json.dumps(spec),now,now)); out.append(id)
 return out
def _wp_from_ready(c,ctx,s,ready,project):
 p=WP_BY.get(ready) if isinstance(ready,str) else None
 if not p: raise ValueError('Start from one of '+', '.join(WP_BY)+', or from an empty page')
 if not _wg._wg_may_build(ctx,s): raise Forbidden("The hub's owners have turned off building widgets for people: start from an empty page, or ask an owner")
 if p['project'] and (not isinstance(project,str) or not project.strip()): raise ValueError('Choose the project it is about')
 use=[w for w in p['widgets'] if not _wg._wg_source_why(ctx,s,w['spec']['source'])]
 if not use: raise ValueError('There is nothing on that page you may read')
 specs=[]
 for w in use:
  spec=json.loads(json.dumps(w['spec']))
  if spec['filters'].get('project')=='@this': spec['filters']['project']=project.strip()
  specs.append(_wg._wg_spec(spec))
 ids=_wp_new_widgets(c,ctx,specs)
 return dict(order=ids,size={i:x['size'] for i,x in zip(ids,specs)},removed=[],hidden={},place={i:dict(x=w['x'],w=w['w'],h=w['h']) for i,w in zip(ids,use)})
def _wp_copy(c,ctx,s,like):
 src=wp_row(c,ctx,like); lay=_wg._wg_resolve(c,ctx,like,s); lay.pop('came',None)
 mine=[i for i in lay['order'] if i.startswith('w_') and c.execute('SELECT 1 FROM widget_defs WHERE id=? AND owner=?',(i,ctx['person'])).fetchone()]
 specs=[_wg._wg_load(c.execute('SELECT * FROM widget_defs WHERE id=?',(i,)).fetchone())['spec'] for i in mine]
 new=dict(zip(mine,_wp_new_widgets(c,ctx,specs)))
 return src,dict(order=[new.get(i,i) for i in lay['order']],removed=[],hidden={},**{k:{new.get(i,i):v for i,v in lay[k].items()} for k in ('size','place')})
def _wp_save(ctx_of,name='',icon='',id='',ready='',project='',like=''):
 if ready and like: raise ValueError('Start from a ready-made page or from a copy, not both')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ctx=ctx_of(c); s=_wg._wg_settings(c); now=time.time()
  if id=='project' and ready:   # the section on a project's Overview, filled with widgets about "this project"
   _wg._wg_page(c,ctx,'project')
   if _wg._wg_resolve(c,ctx,'project',s)['order']: raise ValueError('There are widgets on it already')
   _wg._wg_layout_store(c,ctx['person'],'project',_wp_from_ready(c,ctx,s,ready,'@this'))
   return dict(_wg._wg_answer(c,ctx),id=id)
  if id:
   r=wp_row(c,ctx,id)
   if r['owner']!=ctx['person']: raise Forbidden('Only the person who made a page names it')
   if ready or like: raise ValueError('ready and like are for a new page')
   c.execute('UPDATE widget_pages SET name=?,icon=?,updated=? WHERE id=?',(_wp_name(name) if name else r['name'],_wp_icon(icon) if icon else r['icon'],now,id))
   return dict(_wg._wg_answer(c,ctx),id=id)
  if c.execute('SELECT COUNT(*) FROM widget_pages WHERE owner=?',(ctx['person'],)).fetchone()[0]>=WP_MAX: raise ValueError(f'You keep up to {WP_MAX} pages of your own: remove one first')
  lay=None
  if ready: lay=_wp_from_ready(c,ctx,s,ready,project); name=name or WP_BY[ready]['name']; icon=icon or WP_BY[ready]['icon']
  elif like:
   src,lay=_wp_copy(c,ctx,s,like); icon=icon or src['icon']; name=name or src['name'][:WP_NAME_MAX-7].strip()+' (copy)'
  id='d_'+secrets.token_hex(6)
  c.execute('INSERT INTO widget_pages(id,owner,name,icon,created,updated) VALUES(?,?,?,?,?,?)',(id,ctx['person'],_wp_name(name),_wp_icon(icon),now,now))
  if lay: _wg._wg_layout_store(c,ctx['person'],id,lay)
  if like:   # beside the page it was copied from
   tabs=_wp_tabs(c,ctx['person']); order=[b['id'] for b in _wg._wg_answer(c,ctx)['boards'] if b['id']!=id]; order.insert(order.index(like)+1 if like in order else len(order),id); _wp_tabs_store(c,ctx['person'],dict(tabs,order=order))
  return dict(_wg._wg_answer(c,ctx),id=id)
def _wp_tabs_store(c,person,tabs):
 c.execute('INSERT INTO widget_page_tabs(person,data,updated) VALUES(?,?,?) ON CONFLICT(person) DO UPDATE SET data=excluded.data,updated=excluded.updated',(person,json.dumps(tabs),time.time()))
def _wp_tabs_set(ctx_of,order=None,off=None):
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ctx=ctx_of(c); seen={r['id']:r for r in _wp_seen(c,ctx)}; tabs=_wp_tabs(c,ctx['person'])
  for k,v in (('order',order),('off',off)):
   if v is None: continue
   if not isinstance(v,list) or len(v)>WP_TABS_MAX or not all(isinstance(x,str) for x in v): raise ValueError(f'{k} is a list of page ids')
   for x in v:
    if x not in seen: raise ValueError('One of those pages is not there any more: look again')
    if k=='off' and seen[x]['owner']==ctx['person']: raise ValueError('A page of your own is removed, not taken off your tabs')
   tabs[k]=list(dict.fromkeys(v))
  _wp_tabs_store(c,ctx['person'],tabs); return _wg._wg_answer(c,ctx)

# ---- removing, with Undo -----------------------------------------------------------------------------------------------------------------
def _wp_remove(ctx_of,id,undo=False):
 if not isinstance(undo,bool): raise ValueError('undo must be true or false')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); ctx=ctx_of(c); r=wp_row(c,ctx,id)
  if r['owner']!=ctx['person']: raise Forbidden('Only the person who made a page removes it. You can take it off your own tabs.')
  on=(_wg._wg_saved(c,ctx['person'],id) or {}).get('order') or []; elsewhere=set()
  for x in c.execute('SELECT layout FROM widget_layouts WHERE person=? AND page!=?',(ctx['person'],id)):
   try: elsewhere|=set(json.loads(x[0]).get('order') or [])
   except (ValueError,TypeError,AttributeError): pass
  gone=[i for i in on if isinstance(i,str) and i not in elsewhere and c.execute('SELECT 1 FROM widget_defs WHERE id=? AND owner=? AND shared=0',(i,ctx['person'])).fetchone()]
  marks=','.join('?'*len(gone)); token=''
  if undo:
   token=undo_keep(c,'widget_page',r['name'],dict(page=r,layouts=undo_rows(c,'widget_layouts','page=?',(id,)),widgets=undo_rows(c,'widget_defs',f'id IN ({marks})',gone) if gone else []),person=ctx['person'],who=ctx['key'])
  if gone: c.execute(f'DELETE FROM widget_defs WHERE id IN ({marks})',gone)
  c.execute('DELETE FROM widget_layouts WHERE page=?',(id,)); c.execute('DELETE FROM widget_pages WHERE id=?',(id,))
  return dict(_wg._wg_answer(c,ctx),removed=id,widgets_gone=len(gone),**({'undo':token} if token else {}))
def _wp_restore(c,p,ctx,row):
 """The page as it was: its widgets, everyone's layout of it and its place among the tabs (their order still names it)."""
 r=p['page']
 if c.execute('SELECT 1 FROM widget_pages WHERE id=?',(r['id'],)).fetchone(): raise ValueError('it is already back')
 if c.execute('SELECT COUNT(*) FROM widget_pages WHERE owner=?',(r['owner'],)).fetchone()[0]>=WP_MAX: raise ValueError(f'you keep up to {WP_MAX} pages of your own: remove one first')
 if c.execute('SELECT COUNT(*) FROM widget_defs WHERE owner=?',(r['owner'],)).fetchone()[0]+len(p['widgets'])>_wg.WG_PER_PERSON: raise ValueError(f'you keep up to {_wg.WG_PER_PERSON} widgets: delete some first')
 undo_put(c,'widget_pages',r)
 for x in p['widgets']: undo_put(c,'widget_defs',x)
 for x in p['layouts']: undo_put(c,'widget_layouts',x)
undo_kind('widget_page',_wp_restore,owner=False,noun=('page','pages'))
def wp_forget_person(c,user):
 """A deleted person's pages, tabs, and what others arranged of those pages (hubstore/data_rules.py)."""
 for (id,) in c.execute('SELECT id FROM widget_pages WHERE owner=?',(user,)).fetchall(): c.execute('DELETE FROM widget_layouts WHERE page=?',(id,))
 c.execute('DELETE FROM widget_pages WHERE owner=?',(user,)); c.execute('DELETE FROM widget_page_tabs WHERE person=?',(user,))

# ---- the portal's operations (server.py passes _actor) and a person's own page's ------------------------------------------------------------
def widget_page_save(name: str='',icon: str='',id: str='',ready: str='',project: str='',like: str='',_actor=None):
 """Admin (portal): make a page of widgets (no id), or name one of yours again (id; name and icon, left out they stay). ready: start from a
 ready-made page (widgets_get ready_pages: week, costs, project, machines), with project for the one about a project; like: copy a page you see. Up to 12 pages
 of your own, 20 widgets a page. id "project" with ready: fill the section on a project's Overview while it is empty."""
 return _wp_save(lambda c:_wg._wg_portal(c,_actor),name,icon,id,ready,project,like)
def widget_page_tabs(order: list | None=None,off: list | None=None,_actor=None):
 """Admin (portal): the order of your pages' tabs (page ids), and the shared pages you took off them (off)."""
 return _wp_tabs_set(lambda c:_wg._wg_portal(c,_actor),order,off)
def widget_page_remove(id: str,undo: bool=False,_actor=None):
 """Admin (portal): remove a page you made, with the widgets of yours that are on no other page of yours and not shared. undo: keep it all for an
 hour and answer with `undo`, the value undo_restore takes."""
 return _wp_remove(lambda c:_wg._wg_portal(c,_actor),id,undo)
def widget_page_share(id: str,everyone: bool=False,groups: list | None=None,widgets: bool=False,_actor=None):
 """Admin (portal), owners, hubs for more than one person: share a page of yours with everyone or with groups (their ids), or with neither to stop
 sharing any page. widgets: also share the page's own widgets, which others do not see otherwise. Each viewer reads every widget with their own rights."""
 _owner_actor(_actor)
 if not isinstance(everyone,bool) or not isinstance(widgets,bool): raise ValueError('everyone and widgets are true or false')
 groups=groups or []
 if not isinstance(groups,list) or len(groups)>WP_GROUPS_MAX or not all(isinstance(g,str) for g in groups): raise ValueError('groups is a list of group ids')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); _wg._wg_multi(c); ctx=_wg._wg_portal(c,_actor); r=wp_row(c,ctx,id)
  if (everyone or groups) and r['owner']!=ctx['person']: raise Forbidden("Share your own pages: this one is someone else's")
  for g in groups:
   if not c.execute('SELECT 1 FROM hub_groups WHERE id=?',(g,)).fetchone(): raise ValueError('No such group')
  now=time.time(); c.execute('UPDATE widget_pages SET everyone=?,grps=?,updated=? WHERE id=?',(int(everyone),json.dumps([] if everyone else list(dict.fromkeys(groups))),now,id))
  if widgets and (everyone or groups):
   for w in _wp_kept(c,r,(_wg._wg_saved(c,ctx['person'],id) or {}).get('order') or []): c.execute('UPDATE widget_defs SET shared=1,updated=? WHERE id=? AND owner=?',(now,w,ctx['person']))
  return dict(_wg._wg_answer(c,ctx),id=id)
def me_widget_page_save_of(device_id,name='',icon='',id='',ready='',project='',like=''): return _wp_save(lambda c:_wg._wg_person(c,device_id),name,icon,id,ready,project,like)
def me_widget_page_tabs_of(device_id,order=None,off=None): return _wp_tabs_set(lambda c:_wg._wg_person(c,device_id),order,off)
def me_widget_page_remove_of(device_id,id,undo=False): return _wp_remove(lambda c:_wg._wg_person(c,device_id),id,undo)
