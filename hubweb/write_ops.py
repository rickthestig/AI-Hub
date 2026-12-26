"""The operations of Write it up (hub 1.297.0; hubstore/write_ups.py, static/js/write-up.js, docs/write-it-up.md).

ADMIN, owners only (no narrower admin role has them, deny by default): the hub's own account and each co-owner with drafts of their own (_actor says whose).
Looking at the facts, the text for a chat and reading a draft are not audited; having one written, changing, stopping and deleting it are (never the
words). Saving a draft into the project is an ordinary save (patch_files). None is for a key."""
from hubstore import write_ups as wu

def _of(_actor): return (_actor or {}).get('user') or ''
def write_up_look(project_id: str,kind: str='cv',since='',tz: str='',utc_offset: int | None=None,_actor=None):
 """Admin (portal), owners: the facts a text about this project could be made from, with no model, who could write it now and your last drafts. since: a
 revision's number or a day (2026-12-01); empty: from the start. tz, else utc_offset (minutes east of UTC): your zone, for the days in the facts (1.312.6)."""
 wu.wu_zone(tz,utc_offset)
 return wu.wu_look(_of(_actor),project_id,kind,since)
def write_up_text(project_id: str,kind: str,picked: list,for_whom: str='',length: str='short',since='',form: str='chat',tz: str='',utc_offset: int | None=None,_actor=None):
 """Admin (portal), owners: the ticked facts as one text, for any chat with the rules (form chat) or alone (form sheet). Nothing is sent."""
 wu.wu_zone(tz,utc_offset)
 return wu.wu_text(project_id,kind,picked,for_whom,length,since,form)
def write_up_write(project_id: str,kind: str,picked: list,writer: dict,for_whom: str='',length: str='short',since='',tz: str='',utc_offset: int | None=None,_actor=None):
 """Admin (portal), owners: have one writer ({computer, agent, model}, from write_up_look) write a draft from the ticked facts."""
 wu.wu_zone(tz,utc_offset)
 return wu.wu_write(_of(_actor),project_id,kind,picked,writer,for_whom,length,since)
def write_up_get(id: str,_actor=None):
 """Admin (portal), owners: a draft of yours, with the facts its sentences come from."""
 return wu.wu_get(_of(_actor),id)
def write_up_edit(id: str,text: str,_actor=None):
 """Admin (portal), owners: keep your own wording of a draft."""
 return wu.wu_edit(_of(_actor),id,text)
def write_up_stop(id: str,_actor=None):
 """Admin (portal), owners: stop the draft that is being written."""
 return wu.wu_stop(_of(_actor),id)
def write_up_forget(id: str,_actor=None):
 """Admin (portal), owners: delete a draft of yours."""
 return wu.wu_forget(_of(_actor),id)
ADMIN={f.__name__:f for f in (write_up_look,write_up_text,write_up_write,write_up_get,write_up_edit,write_up_stop,write_up_forget)}
UNAUDITED=('write_up_look','write_up_text','write_up_get')
