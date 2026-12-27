"""The operations of Bring your work over (hub 1.331.0; hubstore/bring_work.py, static/js/bring-work.js, docs/bring-your-work.md).

ADMIN, owners only (no narrower admin role has them, deny by default): the hub's own account and each co-owner, with notes and imports of their own (_actor says whose).
Looking and checking are not audited; making and taking out are, never the words. None is for a key: an agent can't bring anything in this way."""
from hubstore import bring_work as bw

def _of(_actor): return (_actor or {}).get('user') or ''
def bring_work_look(_actor=None):
 """Admin (portal), owners: the projects things may go to, and what you brought in before."""
 return bw.bring_work_look(_of(_actor))
def bring_work_check(source: str,items: list,_actor=None):
 """Admin (portal), owners: for up to 50 things ({key, title, text, kind}) which were brought in before and what reads like planted instructions. Keeps nothing."""
 return bw.bring_work_check(_of(_actor),source,items)
def bring_work_save(id: str,name: str,source: str,items: list,project_id: str='',_actor=None):
 """Admin (portal), owners: make up to 50 things as quick notes and paused tasks, under one import (id, the page's own). The same call again makes nothing twice."""
 return bw.bring_work_save(_of(_actor),id,name,source,project_id,items)
def bring_work_undo(id: str,_actor=None):
 """Admin (portal), owners: take one import out again. What was changed, sorted or resumed since stays and is named."""
 return bw.bring_work_undo(_of(_actor),id)
ADMIN={f.__name__:f for f in (bring_work_look,bring_work_check,bring_work_save,bring_work_undo)}
UNAUDITED=('bring_work_look','bring_work_check')
