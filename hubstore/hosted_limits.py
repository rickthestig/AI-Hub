"""A team's limits when this hub runs as one team's hub on the hosted service (docs/hosted-hub.md, Plans and limits).

Off unless AI_HOSTED_LIMITS names the limits file the service's control plane writes for this team; every ordinary hub (single-user or
multi-user) never sets it, so nothing here changes it. When set, the file says:
- suspended (with a reason): saves, new projects, new people and new keys are refused; reading and exporting still work
- limits.max_projects / max_people / max_keys: adding one more past the limit is refused
- over_storage: the team's folder is past its plan's storage; saves that add or change files are refused (removing files is allowed)
A missing or unreadable file refuses those same changes, so a hosted team's hub never runs without its limits."""
import json, os
from hubstore.save_hooks import Refused, register_check

SSO_PORTAL_LABEL='Portal sign-in (SSO)'   # hubstore/sso.py: a person's sign-in key, not a computer or app key
_cache={'key':None,'doc':None}
NAMES={'projects':'projects','people':'people','keys':'computer and app keys'}

def on(): return bool(os.environ.get('AI_HOSTED_LIMITS','').strip())
def current():
 """The limits file as a dict, re-read when it changes; None when this hub is not a hosted team's hub."""
 p=os.environ.get('AI_HOSTED_LIMITS','').strip()
 if not p: return None
 try:
  st=os.stat(p); key=(p,st.st_mtime_ns,st.st_size)
  if _cache['key']!=key:
   with open(p,encoding='utf-8') as f: doc=json.load(f)
   if not isinstance(doc,dict): raise ValueError('not an object')
   _cache.update(key=key,doc=doc)
  return _cache['doc']
 except (OSError,ValueError):
  return {'suspended':True,'reason':"This team hub can't read its limits from the hosted service: ask the people who run it",'limits':{}}
def count(c,what):
 if what=='projects':
  return c.execute('SELECT COUNT(*) FROM projects p LEFT JOIN project_flags f ON f.project=p.id WHERE f.archived IS NULL').fetchone()[0]
 if what=='people':   # the owner has no row
  return c.execute('SELECT COUNT(*) FROM users WHERE disabled IS NULL').fetchone()[0]+1
 if what=='keys':     # computer and app keys: not a person's sign-in key, and not a connected app's hourly key
  return c.execute('SELECT COUNT(*) FROM tokens WHERE expires IS NULL AND label!=?',(SSO_PORTAL_LABEL,)).fetchone()[0]
 raise ValueError(what)
def refusal(c,what):
 """Why one more of `what` (projects, people or keys) may not be added now, or '' when it may (always '' on an ordinary hub)."""
 doc=current()
 if doc is None: return ''
 if doc.get('suspended'): return str(doc.get('reason') or 'This team is suspended')[:200]
 cap=(doc.get('limits') or {}).get('max_'+what)
 if cap is None: return ''
 if count(c,what)>=int(cap): return f"This team's plan allows {int(cap)} {NAMES[what]}: ask the people who run this service for a bigger plan"
 return ''
def check(c,what):
 """Raise ValueError when one more of `what` may not be added (the callers' usual refusal)."""
 why=refusal(c,what)
 if why: raise ValueError(why)

@register_check
def _hosted_save_check(c,project_id,base_manifest,new_manifest,holder,settings):
 doc=current()
 if doc is None: return None
 if doc.get('suspended'): raise Refused(str(doc.get('reason') or 'This team is suspended')[:200],{'hosted':'suspended'})
 if doc.get('over_storage'):
  adds=any(p not in (base_manifest or {}) or (base_manifest or {}).get(p)!=v for p,v in (new_manifest or {}).items())
  if adds: raise Refused("This team is past its plan's storage: remove files or ask the people who run this service for a bigger plan",{'hosted':'over_storage'})
 return None
