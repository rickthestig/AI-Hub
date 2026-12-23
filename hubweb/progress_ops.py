"""The operations of progress pages (hub 1.260.0; hubstore/progress_pages.py, static/js/progress-page.js, docs/progress-page.md): the portal's alone, on a hub for one
person and for a team alike. Owners make and change them; owners and security admins turn one off or remove it; auditors and security admins see that there is
one, not its words. No key, MCP tool or agent reads or changes one: an agent's note could carry anything outside.

What opens words to the outside asks for a fresh sign-in: making one, a new address, and of progress_set turning a page on again, another end and new steps
(opens, which server.py asks). So does the switch for all pages outside when it goes on, since it opens them again. Closing one never does. The audit trail gets who did what to which page, never the words (hubweb/audit_web.py)."""
import store

def progress_pages_get(project_id: str='',_actor=None):
 """Admin (portal): the progress pages of a project, or of the whole hub without one: whether each is on, until when, how often it was opened and when last, and
 how many of its steps are done. Never an address (progress_copy). For owners also the words, and with a project what a page can show: pick, its board items and
 the open tasks for people."""
 return store.progress_pages_of(project_id,_actor)
def progress_preview(project_id: str='',id: str='',title: str | None=None,about: str | None=None,steps: list | None=None,note: str='',expires_days: int | None=None,_actor=None):
 """Admin (portal), owners: what the visitor would get, before anything is kept (html), and what to think about first (asks: words that name a computer, a person or
 another project of this hub). Give a project with the words of a new page, or a page's id with what would change. Refuses what making it would refuse."""
 from hubweb import progress_web   # here: it needs audit_web, which needs operations.py, which needs this module
 view,asks=store.progress_preview_of(project_id,id,title,about,steps,note,expires_days,_actor)
 return dict(html=progress_web.render(view).body.decode(),asks=asks)
def progress_make(project_id: str,title: str,about: str='',steps: list | None=None,note: str='',label: str='',expires_days: int=store.PP_DEFAULT_DAYS,names_ok: bool=False,_actor=None):
 """Admin (portal), owners: make a page that anyone with its address can read, without an account (fresh sign-in; Pages people outside can open must be on). steps:
 [{kind: board, person or hand, ref: the board item or task for a person, words: what people outside read, waits: '', you or other, state: for one of your own
 todo, doing or done}] in order. note: where it stands. label: who it is for, which only owners see. expires_days 30, 90 (default), 365 or 0 for never. names_ok: words
 that name something of this hub (progress_preview says which) may stay. The answer holds the path once (remote/progress/<token>); progress_copy gives it again."""
 return store.progress_make_of(project_id,title,about,steps,note,label,expires_days,names_ok,_actor)
def progress_set(id: str,title: str | None=None,about: str | None=None,label: str | None=None,expires_days: int | None=None,on: bool | None=None,steps: list | None=None,version: int | None=None,names_ok: bool=False,_actor=None):
 """Admin (portal), owners: change a page. Leave out what stays. steps is the whole list in its new order, each with its id; one without an id is new. on true turns
 it on again. version: the page's as you read it, so nothing another owner changed since is lost. A new step, on and expires_days ask for a fresh sign-in."""
 return store.progress_set_of(id,title,about,label,expires_days,on,steps,version,names_ok,_actor)
def progress_note(id: str,words: str='',note: str='',names_ok: bool=False,_actor=None):
 """Admin (portal), owners: write where it stands. Everybody with the address reads it at once. note, the id of an earlier one: put these words in its place, or with
 no words take it away."""
 return store.progress_note_of(id,words,note,names_ok,_actor)
def progress_renew(id: str,_actor=None):
 """Admin (portal), owners: a new address for a page (fresh sign-in). The old one opens nothing from now on."""
 return store.progress_renew_of(id,_actor)
def progress_copy(id: str,_actor=None):
 """Admin (portal), owners: a page's path again (remote/progress/<token>), from the copy the hub keeps sealed with its web token."""
 return store.progress_copy_of(id,_actor)
def progress_off(id: str,_actor=None):
 """Admin (portal), owners and security admins: turn a page off at once. It stays listed, and an owner can turn it on again."""
 return store.progress_off_of(id,_actor)
def progress_remove(id: str,_actor=None):
 """Admin (portal), owners and security admins: remove a page with its steps and notes. Its address stops for good."""
 return store.progress_remove_of(id,_actor)
def opens(op,args):
 """'progress_make', whose fresh sign-in counts, when this progress_set, or the switch for pages outside, opens something to the outside, else ''."""
 if op=='share_links_hub_set': return 'progress_make' if isinstance(args,dict) and args.get('on') else ''
 if op!='progress_set' or not isinstance(args,dict): return ''
 steps=args.get('steps'); new=isinstance(steps,list) and any(store.pp_new_step(s) for s in steps)
 return 'progress_make' if new or args.get('on') is not None or args.get('expires_days') is not None else ''

ADMIN={f.__name__:f for f in (progress_pages_get,progress_preview,progress_make,progress_set,progress_note,progress_renew,progress_copy,progress_off,progress_remove)}
UNAUDITED=('progress_pages_get','progress_preview')
