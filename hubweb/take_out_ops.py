"""The operations of Take this work back out (hub 1.271.0; hubstore/take_out.py, static/js/take-out.js, docs/take-work-back-out.md).

ADMIN: the portal's, and an owner's (deny by default for the narrower admin roles, hubstore/admins.py), who may change any project. take_out_look only reads.
take_out_make makes a proposed change, which waits for a yes like every other, and with it at most one task on the board; it is audited. No operation for a key,
no MCP tool and none on a person's own page, which shows no board and no history."""
from hubstore import take_out as to
from hubstore.admins import _owner_actor, admin_name

def take_out_look(task: str='',project_id: str='',revision: int=0,back: str='',_actor=None):
 """Admin (portal), owners: what would go and what stays when the work of a board task or item (task), of one revision (project_id and revision) is taken back
 out, or a take-out is put back (back: its id): files with the lines that go, clashes with later work, the later tasks on the same files, what other projects use
 of them. Changes nothing."""
 _owner_actor(_actor); return to.take_look(task,project_id,revision,back)
def take_out_make(look: str,choices: dict | None=None,task: str='',project_id: str='',revision: int=0,back: str='',_actor=None):
 """Admin (portal), owners: make the proposed change of a look (look: its digest). choices: for each file that clashes leave (stays as it is), old (the old lines
 come back) or agent (a task on the board). Answers {changed: true, view} and makes nothing when the project moved on and it looks different now."""
 _owner_actor(_actor); return to.take_make(look,choices,admin_name(_actor) if _actor else 'You (portal)',task,project_id,revision,back)
ADMIN={f.__name__:f for f in (take_out_look,take_out_make)}
UNAUDITED=('take_out_look',)
