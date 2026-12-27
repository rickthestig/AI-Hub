"""The operations of pages online (hub 1.333.0; hubstore/online_pages.py, static/js/online.js, docs/put-it-online.md): the portal's alone. Owners put pages online, update
them and set the address; owners and security admins take one down, remove one or turn them all off; auditors read the list. No key, MCP tool, agent or admin API key
does any of it, and the hub does nothing here by itself: what an agent wrote goes out only by an owner's own press (server.py: a signed-in page, a fresh sign-in).
Closing never asks for a fresh sign-in. The audit trail gets who put which revision where."""
import store
from hubstore.policy import Forbidden

def _hand(by_hand):
 """What puts something where anybody can read it is a person's press at a signed-in page, never a script's with the web token."""
 if not by_hand: raise Forbidden('Only a person who is signed in to the portal can put a page online. If this hub has its own sign-in off, turn it on first (Settings, Account, Sign-in and passkeys)')

def online_get(project_id: str='',_actor=None):
 """Admin (portal): the pages this hub has online, of one project or of all: the address, since when, which revision, what it may load from elsewhere, until when, how often
 opened, and how many of its files are other in the project now. And whether pages online are on, their host, and when its check page was last opened."""
 return store.online_pages_of(project_id,_actor)
def online_hub_set(on: bool | None=None,host: str | None=None,_actor=None,_by_hand: bool=False):
 """Admin (portal), owners: the host whose names are pages (pages.example.net, on another domain than the hub's; '' for none), and the switch (fresh sign-in). Another host
 turns the switch off, so that it is seen to work first. Security admins may turn it off, which stops every page at once."""
 if opens('online_hub_set',dict(on=on,host=host)): _hand(_by_hand)
 return store.online_hub_set_of(on,host,_actor)
def online_look(project_id: str='',start: str='',revision: int | None=None,files: list | None=None,hosts: list | None=None,name: str='',id: str='',_actor=None):
 """Admin (portal), owners: what would go online, before anything does. Without start: the pages of the project that could be one. Else each file with whether it goes along
 (files: the paths to send; left out, those the page names), the other sites it asks for (wants; hosts: those it may load from), what keeps it off (stops), what to say
 yes to (asks), what it names and is not there (missing), and seen, which online_put and online_update take. id: a page that is online, to update."""
 return store.online_look_of(project_id,start,revision,files,hosts,name,id,_actor)
def online_put(project_id: str,start: str,name: str,seen: str,revision: int,files: list,hosts: list | None=None,expires_days: int=0,sure: bool=False,_actor=None,_by_hand: bool=False):
 """Admin (portal), owners: put a page online at https://<name>.<host>/ (fresh sign-in): exactly what online_look showed (seen). Anyone with the address can open it.
 sure: yes to what the look asked about. expires_days 1, 7, 30, 90, 365, or 0 until it is taken down."""
 _hand(_by_hand); return store.online_put_of(project_id,start,name,seen,sure,revision,files,hosts or [],expires_days,_actor)
def online_update(id: str,seen: str,version: int,start: str,revision: int,files: list,hosts: list | None=None,sure: bool=False,_actor=None,_by_hand: bool=False):
 """Admin (portal), owners: put another revision, or other files, in the place of a page that is online (fresh sign-in), as online_look showed them. The address stays."""
 _hand(_by_hand); return store.online_update_of(id,seen,sure,version,start,revision,files,hosts or [],_actor)
def online_set(id: str,name: str | None=None,expires_days: int | None=None,on: bool | None=None,_actor=None,_by_hand: bool=False):
 """Admin (portal), owners: another name (the old address answers nothing from then on), another end counted from now, or on true to put a page back that was taken down
 (fresh sign-in)."""
 _hand(_by_hand); return store.online_set_of(id,name,expires_days,on,_actor)
def online_down(id: str,_actor=None):
 """Admin (portal), owners and security admins: take a page down at once. It stays listed, and an owner can put it back."""
 return store.online_down_of(id,_actor)
def online_remove(id: str,_actor=None):
 """Admin (portal), owners and security admins: remove a page with its files here. Its address stops for good; the project keeps its own files."""
 return store.online_remove_of(id,_actor)
def opens(op,args):
 """'online_put', whose fresh sign-in counts, when this online_hub_set opens something or moves the address, else ''."""
 return 'online_put' if op=='online_hub_set' and isinstance(args,dict) and (args.get('on') or args.get('host') is not None) else ''

ADMIN={f.__name__:f for f in (online_get,online_hub_set,online_look,online_put,online_update,online_set,online_down,online_remove)}
UNAUDITED=('online_get','online_look')
BY_HAND=('online_put','online_update','online_set','online_hub_set')   # server.py says whether a person pressed it
