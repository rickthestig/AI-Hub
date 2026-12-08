"""Teamwork settings (docs/design-teamwork.md): how agents, and later people, share a project. One JSON value in meta('teamwork') over defaults
that depend on the hub mode (single or multi-user), the same pattern as the access settings in hubstore/policy.py. An owner's own choice always
wins over a default, so a value the owner saved is kept even when it equals the default.

Each teamwork subtask adds its keys here:
- subtask 1: merge_saves (allow or never), whether patch_files and checkpoint with merge=true merge a save made on an older revision.
- subtask 2: locks (off, warn or enforce), lock_minutes, lock_max and release_on_stop.
- subtask 3: scratchpad (on or off), scratch_days (how long entries are kept), intent_minutes (an intent's length when the agent names none)
  and intent_saves (warn or off: whether a save that changes what someone else's open intent covers gets a warning).
- subtask 4: the hub mode (set by hub_mode_set in hubstore/users.py, not here) and multi-user mode's extra controls: require_lock (off or on:
  saving a file needs the saver's own lock on it), lock_break_by (owner, or project maintainers too), require_session (on: a save or lock from
  another person's key matches an agent's lock or intent only when the sessions match) and scratch_read (members: every project member reads
  the scratchpad, viewers included; editors: only members who can change the project) and people_deploys (approve: work another person's
  save sends to a computer that is not theirs, such as the owner's deploy server, waits for the owner's approval; rule: follows the project's
  deploy setting like the owner's own saves).
- hub 1.96.0, the clash screen (hubstore/clashes.py): clashes (keep or off: whether a merged save refused on clashing lines is kept for a
  person to settle side by side) and clash_days (how long a kept clash waits before it expires). The same for both modes.
Nothing new is a column: meta already exists, so a rollback is safe."""
import json
from hubstore.db import connect
from hubstore.lookups import _teamwork_meta

HUB_MODES=('single','multi')
LOCK_MINUTES=(5,10,15,30,60,120); LOCK_MAX=(30,60,120,240,480)
SCRATCH_DAYS=(1,3,7,14,30); CLASH_DAYS=(3,7,14,30); INTENT_MINUTES=(15,30,60,120,240,480)
TEAMWORK_CHOICES=dict(merge_saves=('allow','never'),locks=('off','warn','enforce'),lock_minutes=LOCK_MINUTES,lock_max=LOCK_MAX,release_on_stop=('on','off'),
 scratchpad=('on','off'),scratch_days=SCRATCH_DAYS,intent_minutes=INTENT_MINUTES,intent_saves=('warn','off'),
 require_lock=('off','on'),lock_break_by=('owner','maintainers'),require_session=('on','off'),scratch_read=('members','editors'),
 people_deploys=('approve','rule'),approvals_by=('owner','maintainers'),clashes=('keep','off'),clash_days=CLASH_DAYS)
# Multi-user mode's extra controls (subtask 4). A one-person hub neither shows nor applies them, and refuses to save them.
MULTI_ONLY=('require_lock','lock_break_by','require_session','scratch_read','people_deploys','approvals_by')
# hubstore/holders.py reads require_session and hubstore/tasks.py people_deploys from the saved values directly, with these same defaults.
# approvals_by (1.44.0): who decides the approvals inbox besides the owner (hubstore/approvals.py, people signed in with team sign-in).
_MULTI_DEFAULTS=dict(require_lock='off',lock_break_by='owner',require_session='on',scratch_read='members',people_deploys='approve',approvals_by='owner')
_LOCK_DEFAULTS=dict(lock_minutes=15,lock_max=120,release_on_stop='on')
_SCRATCH_DEFAULTS=dict(scratchpad='on',scratch_days=7,intent_minutes=60,intent_saves='warn',clashes='keep',clash_days=14)   # the same for both modes (docs/design-teamwork.md, Settings at a glance)
TEAMWORK_DEFAULTS=dict(single=dict(merge_saves='allow',locks='warn',**_LOCK_DEFAULTS,**_SCRATCH_DEFAULTS),multi=dict(merge_saves='allow',locks='enforce',**_LOCK_DEFAULTS,**_SCRATCH_DEFAULTS,**_MULTI_DEFAULTS))
def _choice(key,value):
 """Whether value is one of key's choices: a bool is never a number of minutes."""
 return not isinstance(value,bool) and value in TEAMWORK_CHOICES.get(key,())
_teamwork_saved=_teamwork_meta
def hub_mode(c):
 """single (the default) or multi. Changed only by hub_mode_set (hubstore/users.py), which lists the people's keys a switch back turns off."""
 mode=_teamwork_saved(c).get('mode','single')
 return mode if mode in HUB_MODES else 'single'
def _teamwork_values(c):
 """The settings in force: the defaults of the hub's mode, overlaid with what the owner saved."""
 out=dict(TEAMWORK_DEFAULTS[hub_mode(c)])
 out.update({k:v for k,v in _teamwork_saved(c).items() if k in out and _choice(k,v)})
 return out
def teamwork_settings():
 """The hub's teamwork settings in force (any key may read them): mode (single or multi-user), settings, the choices for each, and own (the
 ones the owner set; the rest follow the mode's defaults). merge_saves: allow (default) lets patch_files and checkpoint with merge=true merge a
 save made on an older revision onto the latest one; never refuses those saves as before. locks: off (no locks), warn (a save that touches someone
 else's lock goes through and its answer says whose; the single-user default) or enforce (such a save is refused; the multi-user default).
 lock_minutes: a lock's length when the caller names none; lock_max: the longest lock; release_on_stop: on (a session's locks end when it
 reports stopped to agent_status) or off. scratchpad: on (agents may post intents, notes and questions; the default) or off; scratch_days: how
 long entries are kept; intent_minutes: an intent's length when the agent names none; intent_saves: warn (a save that changes what someone
 else's open intent covers says whose; the default) or off. Multi-user hubs only (multi_only names them): require_lock off (default) or on
 (saving a file needs your own lock on it); lock_break_by owner (default: only the portal breaks locks) or maintainers (project maintainers may
 call lock_break too); require_session on (default: a save or lock from another person's key is the same holder as an agent's lock or intent
 only when the sessions match) or off; scratch_read members (default: viewers read the scratchpad too) or editors; people_deploys approve
 (default: what another person's save sends to someone else's computer waits for the owner's approval) or rule (the project's deploy setting).
 clashes (1.96.0): keep (default: a save with merge=true refused because both sides changed the same lines is kept, and waits in Approvals for a
 person to pick what to keep on the clash screen) or off (refused and forgotten, as before); clash_days: how long a kept clash waits."""
 with connect() as c:
  saved=_teamwork_saved(c); mode=hub_mode(c)
  return dict(mode=mode,modes=list(HUB_MODES),settings=_teamwork_values(c),choices={k:list(v) for k,v in TEAMWORK_CHOICES.items() if mode=='multi' or k not in MULTI_ONLY},
   multi_only=list(MULTI_ONLY),own=sorted(k for k in saved if k in TEAMWORK_CHOICES and (mode=='multi' or k not in MULTI_ONLY)))
def _teamwork_checked(key,value):
 if key not in TEAMWORK_CHOICES: raise ValueError(f'Unknown teamwork setting: {key}')
 if value is not None and not _choice(key,value): raise ValueError(f"{key} must be one of: {', '.join(map(str,TEAMWORK_CHOICES[key]))}")
 return value
def teamwork_settings_set(settings: dict):
 """Admin (portal): change some teamwork settings, e.g. {"merge_saves": "never"}, {"locks": "enforce", "lock_minutes": 30} or {"scratchpad": "off"}. Settings not
 named keep their value; null goes back to the hub mode's default. A default lock length longer than the longest lock is refused, and so is
 requiring a lock to save (require_lock on) while locks are off."""
 if not isinstance(settings,dict) or not settings: raise ValueError('Name at least one setting to change')
 with connect() as c:
  c.execute('BEGIN IMMEDIATE'); saved=_teamwork_saved(c); mode=hub_mode(c)
  for k,v in settings.items():
   if _teamwork_checked(k,v) is not None and k in MULTI_ONLY and mode!='multi': raise ValueError(f'{k} is a multi-user setting: switch the hub to multi-user first (Settings, Teamwork, Hub mode)')
   if _teamwork_checked(k,v) is None: saved.pop(k,None)
   else: saved[k]=v
  got=dict(TEAMWORK_DEFAULTS[mode]); got.update({k:v for k,v in saved.items() if k in got and _choice(k,v)})
  if got['lock_minutes']>got['lock_max']: raise ValueError(f"The default lock length ({got['lock_minutes']} minutes) cannot be longer than the longest lock ({got['lock_max']} minutes)")
  if ('locks' in settings or 'require_lock' in settings) and got.get('require_lock')=='on' and got['locks']=='off':
   raise ValueError('Saving cannot require a lock while locks are off, since nobody could take one: set locks to warn or enforce, or require_lock to off')
  if saved: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('teamwork',?)",(json.dumps(saved,sort_keys=True),))
  else: c.execute("DELETE FROM meta WHERE key='teamwork'")
 return teamwork_settings()
