"""The operations of Suggestions from finished work (hub 1.253.0; hubstore/session_lessons.py, static/js/suggestions.js, docs/lessons.md): look through a
finished session for something worth keeping, and keep, edit or drop what came of it.

ADMIN: the portal's, owners only (deny by default for the narrower admin roles); a suggestion belongs to the person whose session it was, so an owner who
signed in as themselves sees their own (server.py passes _actor). PERSON: the same on a person's own page (me_…): the hub, never the caller, fills
device_id with the portal key of their session, and what they keep is judged as their own memory_save or skill_publish."""
import store
from hubstore import session_lessons as sl

def _who(actor): return (actor or {}).get('user') or ''
def suggestions(limit: int=50,_actor=None):
 """Admin (portal): your suggestions from finished sessions, the ones you decided last, which sessions were looked through, and your settings."""
 return sl.suggestions_of(_who(_actor),'web',limit)
def suggestion_ways(ref: dict,_actor=None):
 """Admin (portal): which agents and models can look through a finished session of yours now ({client, agent, session}, or {task} for a quick task): only
 those on the computer that had it."""
 return sl.suggestion_ways_of(_who(_actor),'web',ref)
def suggestion_look(ref: dict,writer: dict,_actor=None):
 """Admin (portal): have that writer ({computer, agent, model}) look through the session. An agent uses your plan for it."""
 return sl.suggestion_look_of(_who(_actor),'web',ref,writer)
def suggestion_stop(id: str,_actor=None):
 """Admin (portal): stop looking through a session."""
 return sl.suggestion_stop_of(_who(_actor),id)
def suggestion_keep(id: str,name: str='',text: str='',target: str='',project_id: str='',skill: str='',base: str | None=None,version: int | None=None,sure: bool=False,_actor=None):
 """Admin (portal): keep a suggestion, as it is or edited: as a memory (project_id), a hub-wide memory or in a skill. base and version: what you saw there;
 changed since means a conflict. sure: keep it although its text looks like planted instructions."""
 return sl.suggestion_keep_of('web',_who(_actor),id,name,text,target,project_id,skill,base,version,sure)
def suggestion_drop(id: str,_actor=None):
 """Admin (portal): drop a suggestion. The answer's `undo` brings it back for an hour (undo_restore)."""
 return sl.suggestion_drop_of(_who(_actor),id)
def suggestions_set(on: bool | None=None,projects: list | None=None,who: str | None=None,a_day: int | None=None,_actor=None):
 """Admin (portal), with a fresh sign-in: look at your finished sessions by itself, in which projects, who looks (local or plan) and how many a day."""
 return sl.suggestions_set_of(_who(_actor),'web',on,projects,who,a_day)
ADMIN={f.__name__:f for f in (suggestions,suggestion_ways,suggestion_look,suggestion_stop,suggestion_keep,suggestion_drop,suggestions_set)}
UNAUDITED=('suggestions','suggestion_ways')

def _me(device_id): return store.sso_me(device_id)['user']
def me_suggestions(device_id: str,limit: int=50):
 """Your suggestions from finished sessions, your last finished sessions, and your settings."""
 return sl.suggestions_of(_me(device_id),device_id,limit)
def me_suggestion_ways(device_id: str,ref: dict):
 """Which agents and models on the computer that had a session of yours can look through it now."""
 return sl.suggestion_ways_of(_me(device_id),device_id,ref)
def me_suggestion_look(device_id: str,ref: dict,writer: dict):
 """Have that agent or model look through a finished session of yours. An agent uses your plan for it."""
 return sl.suggestion_look_of(_me(device_id),device_id,ref,writer)
def me_suggestion_stop(device_id: str,id: str):
 """Stop looking through a session."""
 return sl.suggestion_stop_of(_me(device_id),id)
def me_suggestion_keep(device_id: str,id: str,name: str='',text: str='',target: str='',project_id: str='',skill: str='',base: str | None=None,version: int | None=None,sure: bool=False):
 """Keep one of your suggestions, as it is or edited, as you: where you may save a memory or publish a skill."""
 return sl.suggestion_keep_of(device_id,_me(device_id),id,name,text,target,project_id,skill,base,version,sure)
def me_suggestion_drop(device_id: str,id: str):
 """Drop one of your suggestions. The answer's `undo` brings it back for an hour (me_undo_restore)."""
 return sl.suggestion_drop_of(_me(device_id),id)
def me_suggestions_set(device_id: str,on: bool | None=None,projects: list | None=None,who: str | None=None,a_day: int | None=None):
 """Look at your finished sessions by itself: on or off, in which projects, who looks and how many a day. Needs a fresh sign-in."""
 return sl.suggestions_set_of(_me(device_id),device_id,on,projects,who,a_day)
PERSON={f.__name__:f for f in (me_suggestions,me_suggestion_ways,me_suggestion_look,me_suggestion_stop,me_suggestion_keep,me_suggestion_drop,me_suggestions_set)}
PERSON_READS={'me_suggestions','me_suggestion_ways'}
