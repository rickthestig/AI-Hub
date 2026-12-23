"""The operations of opening a running preview on another device (hub 1.246.0; storage: hubstore/preview_open.py; the pages: hubweb/preview_web.py and
static/preview.html; docs/open-previews.md).

ADMIN: the portal's: the switches, and opening previews as the hub's own account or as the co-owner who is signed in. PERSON: a person on a team
hub, for the projects they are a member of (me_…): the hub, never the caller, fills device_id with the portal key of their session. Opening, closing
and the switches are in the audit trail; looking is not. Closing or changing one stops its addresses here at once (preview_relay.forget); a switch
ends only what it ends (preview_relay.recheck)."""
import store
from hubweb import preview_relay as relay   # not preview_web: it imports the audit trail's side, which reads operations.py, which imports this

def _of(_actor): return (_actor or {}).get('user') or ''
def _me(device_id): return store.sso_me(device_id)['user']
def _page(person,id):
 v=store.preview_page(person,id); o=v['opening']; quiet=relay.heard(v.pop('device'))
 v['boot']=relay.BOOT; v['address']=relay.oldest(o['id']) if o else None   # the oldest address that still works (preview-page.js)
 if quiet is not None and quiet<=relay.QUIET: v['computer'].update(ready=True,why='')
 if o and relay.seen_live(o['id']): o['live']=True
 return v
def _enter(person,opening):
 r,why=store.po_check(opening) if isinstance(opening,str) else (None,'')
 if not r or r['person']!=person: raise ValueError('No such open preview of yours')
 if why: raise ValueError(why+'. Open the preview again')
 url,own,n=relay.address(opening); return dict(url=url,own=own,boot=relay.BOOT,address=n)
def _open(person,id,hours,service,outside):
 was=store.preview_page(person,id)['opening']; now=store.preview_open(person,id,hours,service,outside)['opening']
 if was and (was['service'],was['outside'])!=(now['service'],now['outside']): relay.forget(now['id'])   # another part or other rules: the page gets a new address
 return _page(person,id)
def _close(person,opening,any_of):
 out=store.preview_close(person,opening,any_of); relay.forget(opening); return out

def preview_open_set(on: bool | None=None,longest: int | None=None,host: str | None=None):
 """Admin, fresh sign-in: let running previews be opened on other devices, or stop it; the longest time (hours); a host name for previews alone."""
 was=store.po_host(); out=store.preview_open_set(on,longest,host)
 if store.po_host()!=was: relay.forget()   # every address is of another kind now
 else: relay.recheck()
 return out
def preview_open_project_set(project_id: str,on: bool):
 """Admin, fresh sign-in: whether this project's previews may be opened on other devices, on a hub for more than one person."""
 out=store.preview_open_project_set(project_id,on); relay.recheck(); return out
def board_preview_page(id: str,_actor=None):
 """Admin: one running preview, its computer, whether it may be opened on this device, and your opening of it."""
 return _page(_of(_actor),id)
def board_preview_open(id: str,hours: int=store.PO_DEFAULT,service: str='',outside: bool=False,_actor=None):
 """Admin: open a running preview for you on another device until `hours` (1 to 8) from now. service: which part, when it has several. outside: let
 the page load scripts, styles and pictures from other sites."""
 return _open(_of(_actor),id,hours,service,outside)
def board_preview_enter(opening: str,_actor=None):
 """Admin: a new address for a preview you opened. It works until the preview closes; the page of the hub asks for it, nobody else needs it."""
 return _enter(_of(_actor),opening)
def board_preview_close(opening: str,_actor=None):
 """Admin: close an opened preview now, yours or anyone's."""
 return _close(_of(_actor),opening,True)
def board_preview_openings(task: str,_actor=None):
 """Admin: who has a preview of this task open now, and whether previews may be opened on this hub."""
 return dict(open=store.po_openings(task),on=store.preview_open_settings()['on'])
ADMIN={f.__name__:f for f in (store.preview_open_settings,preview_open_set,preview_open_project_set,board_preview_page,board_preview_open,board_preview_enter,board_preview_close,board_preview_openings)}
UNAUDITED=('preview_open_settings','board_preview_page','board_preview_enter','board_preview_openings')

def me_previews(device_id: str):
 """The running previews in your projects that you may open."""
 return store.preview_list(_me(device_id))
def me_preview_page(device_id: str,id: str):
 """One running preview of your projects, and your opening of it."""
 return _page(_me(device_id),id)
def me_preview_open(device_id: str,id: str,hours: int=store.PO_DEFAULT,service: str='',outside: bool=False):
 """Open a running preview of one of your projects on another device, as board_preview_open does in the portal."""
 return _open(_me(device_id),id,hours,service,outside)
def me_preview_enter(device_id: str,opening: str):
 """A new address for a preview you opened."""
 return _enter(_me(device_id),opening)
def me_preview_close(device_id: str,opening: str):
 """Close a preview you opened."""
 return _close(_me(device_id),opening,False)
PERSON={f.__name__:f for f in (me_previews,me_preview_page,me_preview_open,me_preview_enter,me_preview_close)}
PERSON_READS={'me_previews','me_preview_page','me_preview_open','me_preview_enter','me_preview_close'}   # a read-only rule never stops these: looking at a preview changes no work
