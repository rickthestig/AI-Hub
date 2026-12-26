"""The operations of quick notes (hub 1.292.0; hubstore/quick_notes.py, static/js/quick-notes.js, docs/quick-notes.md).

ADMIN: the portal's, for every hub admin role, each their own notes and nobody else's: server.py passes _actor, never the caller. PERSON: the same on a
person's own page (me_…): the hub, never the caller, fills device_id with the portal key of their session. There is no operation for a computer's key, an app or
an agent, no MCP tool and nothing in the admin API. What a person writes is in arguments whose names the trail never keeps (audit_web.SECRET_WORDS)."""
import store
from hubstore import ask_files, quick_notes as qn

def _of(_actor): return (_actor or {}).get('user') or ''
def quick_notes_list(q: str='',limit: int=50,done: int=0,_actor=None):
 """Admin (portal): your own quick notes, pinned first, then the newest; done: how many of the sorted ones too; q: words to look for in all of them."""
 return qn.quick_notes_list_of(_of(_actor),q,limit,done)
def quick_note_add(text: str='',project_id: str='',files: list | None=None,once: str='',_actor=None):
 """Admin (portal): keep a note. files: ids quick_note_file_put gave. once: the page's own mark, so that a second press after a lost answer keeps one note."""
 return qn.quick_note_add_of(_of(_actor),text,project_id,files,once)
def quick_note_set(id: str,text: str | None=None,project_id: str | None=None,pinned: bool | None=None,files: list | None=None,_actor=None):
 """Admin (portal): change a note of yours. What is left out stays; files is the whole list."""
 return qn.quick_note_set_of(_of(_actor),id,text,project_id,pinned,files)
def quick_note_sorted(id: str,kind: str,ref_text: str='',name_text: str='',project_id: str='',keep: bool=False,_actor=None):
 """Admin (portal): say what a note of yours became (kind: task, person, memory, file or proposal; ref_text: its id or path). keep: the note stays open."""
 return qn.quick_note_sorted_of(_of(_actor),id,kind,ref_text,name_text,project_id,keep)
def quick_note_back(id: str,_actor=None):
 """Admin (portal): put a sorted note of yours back among the open ones."""
 return qn.quick_note_back_of(_of(_actor),id)
def quick_note_remove(id: str,_actor=None):
 """Admin (portal): delete a note of yours. The answer has `undo`, the value undo_restore takes."""
 return qn.quick_note_remove_of(_of(_actor),id)
def quick_note_file_put(name_text: str,base64_data: str,_actor=None):
 """Admin (portal): one picture or file (base64) for a note; its id goes in that note's files."""
 return ask_files.ask_file_put(_of(_actor),name_text,base64_data)
def quick_note_file_drop(id: str,_actor=None):
 """Admin (portal): forget a file that is in no note yet."""
 return ask_files.ask_file_drop(_of(_actor),id)
def quick_note_file(id: str,_actor=None):
 """Admin (portal): one file of a note of yours: {name, mime, size, data (base64)}."""
 return qn.quick_note_file_of(_of(_actor),id)
def quick_note_files_out(id: str,_actor=None):
 """Admin (portal): copies of a note's files that wait for the board item made of it."""
 return dict(files=qn.quick_note_files_out_of(_of(_actor),id))
ADMIN={f.__name__:f for f in (quick_notes_list,quick_note_add,quick_note_set,quick_note_sorted,quick_note_back,quick_note_remove,quick_note_file_put,quick_note_file_drop,quick_note_file,quick_note_files_out)}
UNAUDITED=('quick_notes_list','quick_note_file')

# ---- a person on their own page ------------------------------------------------------------------------------------------------------------
def _me(device_id): return store.sso_me(device_id)['user']
def me_quick_notes_list(device_id: str,q: str='',limit: int=50,done: int=0):
 """Your own quick notes."""
 return qn.quick_notes_list_of(_me(device_id),q,limit,done)
def me_quick_note_add(device_id: str,text: str='',project_id: str='',files: list | None=None,once: str=''):
 """Keep a note of your own."""
 return qn.quick_note_add_of(_me(device_id),text,project_id,files,once,who=device_id)
def me_quick_note_set(device_id: str,id: str,text: str | None=None,project_id: str | None=None,pinned: bool | None=None,files: list | None=None):
 """Change a note of yours."""
 return qn.quick_note_set_of(_me(device_id),id,text,project_id,pinned,files,who=device_id)
def me_quick_note_remove(device_id: str,id: str):
 """Delete a note of yours; me_undo_restore brings it back for an hour."""
 return qn.quick_note_remove_of(_me(device_id),id)
def me_quick_note_file_put(device_id: str,name_text: str,base64_data: str):
 """One picture or file for a note of yours."""
 return ask_files.ask_file_put(_me(device_id),name_text,base64_data)
def me_quick_note_file_drop(device_id: str,id: str):
 """Forget a file that is in no note yet."""
 return ask_files.ask_file_drop(_me(device_id),id)
def me_quick_note_file(device_id: str,id: str):
 """One file of a note of yours."""
 return qn.quick_note_file_of(_me(device_id),id)
PERSON={f.__name__:f for f in (me_quick_notes_list,me_quick_note_add,me_quick_note_set,me_quick_note_remove,me_quick_note_file_put,me_quick_note_file_drop,me_quick_note_file)}
PERSON_READS={'me_quick_notes_list','me_quick_note_file'}
