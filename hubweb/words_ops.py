"""The operations of My words (hub 1.305.0; hubstore/my_words.py, static/js/my-words.js, docs/my-words.md), and of Use again for a request's files.

ADMIN: the portal's, for every hub admin role, each their own words and nobody else's: server.py passes _actor, never the caller. PERSON: the same on a
person's own page (me_…): the hub, never the caller, fills device_id with the portal key of their session. There is no operation for a computer's key, an app or
an agent, no MCP tool and nothing in the admin API. What a person writes is in arguments whose names the trail never keeps (audit_web.SECRET_WORDS)."""
import store
from hubstore import my_words as mw

def _of(_actor): return (_actor or {}).get('user') or ''
def my_words_list(_actor=None):
 """Admin (portal): the short texts you keep, the ones you used last first."""
 return mw.my_words_list_of(_of(_actor))
def my_words_save(name_text: str,words_text: str,id: str='',_actor=None):
 """Admin (portal): keep a text under a name, or change the one with this id."""
 return mw.my_words_save_of(_of(_actor),name_text,words_text,id)
def my_words_used(id: str,values_text: dict | None=None,_actor=None):
 """Admin (portal): one went into a box. values_text: what you answered for its blanks, for the next time."""
 return mw.my_words_used_of(_of(_actor),id,values_text)
def my_words_remove(id: str,_actor=None):
 """Admin (portal): delete one. The answer has `undo`, the value undo_restore takes."""
 return mw.my_words_remove_of(_of(_actor),id)
def request_files_again(files: list,_actor=None):
 """Admin (portal): copies of the files of an earlier request that wait for a new one like it."""
 return mw.request_files_again_of(_of(_actor),files)
WORDS=('my_words_list','my_words_save','my_words_used','my_words_remove')
ADMIN={f.__name__:f for f in (my_words_list,my_words_save,my_words_used,my_words_remove,request_files_again)}
UNAUDITED=('my_words_list','my_words_used')   # used: each time words go into a box, which says nothing of anybody's work

# ---- a person on their own page ------------------------------------------------------------------------------------------------------------
def _me(device_id): return store.sso_me(device_id)['user']
def me_my_words_list(device_id: str):
 """The short texts you keep, the ones you used last first."""
 return mw.my_words_list_of(_me(device_id))
def me_my_words_save(device_id: str,name_text: str,words_text: str,id: str=''):
 """Keep a text under a name, or change the one with this id."""
 return mw.my_words_save_of(_me(device_id),name_text,words_text,id,who=device_id)
def me_my_words_used(device_id: str,id: str,values_text: dict | None=None):
 """One went into a box."""
 return mw.my_words_used_of(_me(device_id),id,values_text)
def me_my_words_remove(device_id: str,id: str):
 """Delete one; me_undo_restore brings it back for an hour."""
 return mw.my_words_remove_of(_me(device_id),id)
PERSON={f.__name__:f for f in (me_my_words_list,me_my_words_save,me_my_words_used,me_my_words_remove)}
PERSON_READS={'me_my_words_list'}
