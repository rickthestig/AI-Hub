"""The operations of the page that says what is wrong (hub 1.248.0; storage and checks: hubstore/hub_health.py; pages: static/js/hub-health.js on
Status, static/js/me-health.js on a person's own page; docs/hub-health.md).

ADMIN: hub_health is for those who may read hub_status in full (owners, security admins, auditors); fixing and leaving a line are owners'. A fix
counts as the operation behind it (behind): that one's fresh sign-in is asked for, and that one's name is written in the audit log and the audit
trail (server.py).
PERSON: me_health, a person's own computers and keys on their own page.
Kept apart from operations.py, which imports this."""
import store
from hubweb import first_run, oauth_store, portal_login

def hub_health(again: bool=False):
 """Admin (portal): what is wrong with this hub now, worst first, each with what it means for you, since when, and one button that fixes it or the steps
 only a person can do; what a fix is waiting for; what was fixed in the last hour; lines somebody left; and every check that found nothing.
 again: look now instead of using a look of up to 30 seconds ago. Asks nothing outside the hub and changes nothing."""
 return _fresh(store.health_view(again))
def hub_health_fix(id: str,_actor=None):
 """Admin (portal), owners: press the button of one problem (its id from hub_health). The hub looks again first, runs that problem's own fix and
 looks once more: state fixed, asked (it waits, for a computer or a test), wrong (why, in text) or gone (it was fixed meanwhile)."""
 out=store.health_fix(id,_actor); _fresh(out['health']); return out
def hub_health_leave(id: str,days: int=7,_actor=None):
 """Admin (portal), owners: hide one problem for 1, 7 or 30 days, or bring it back (days 0). It comes back early when it gets worse."""
 return _fresh(store.health_leave(id,days,_actor))
def _fresh(view):
 """Say which buttons ask for a fresh sign-in, as the same button elsewhere does."""
 for p in view['problems']:
  if p['fix']: p['fix']['fresh']=store.health_fix_op(p['id']) in portal_login.STEPUP
 return view
def behind(op,args):
 """The operation whose rules and name count for this call: the one behind a fix, else the call itself."""
 return (store.health_fix_op(args.get('id')) or op) if op=='hub_health_fix' and isinstance(args,dict) else op
def audited(op,args):
 """(operation, arguments) as the audit log and trail write this call: a fix as the operation behind it, on the project or thing it was for."""
 name=behind(op,args)
 if op!='hub_health_fix' or not isinstance(args,dict): return name,args
 kind,_,ref=str(args.get('id') or '').partition(':')
 return name,{('project_id' if kind in ('git-link','peer-link') else 'device_id' if kind=='client-old' else 'id'):ref or kind,'from':'What is wrong'}
def _signin(c,now):
 """What hub_status adds as warnings: the first-run setup is open, or nothing but the proxy's login protects the portal."""
 from hubstore import demo
 if demo.on(): return []
 make=store._hh_problem
 if first_run.is_open(): return [make('setup-open','warn','The first-run setup is still open','Whoever has its code can make the owner\'s sign-in.',None,'','Create your sign-in at '+oauth_store.ISSUER+'/oauth/setup')]
 if not portal_login.required(): return [make('signin-off','warn','Portal sign-in is off','Only the login of the proxy in front protects this portal.',None,'','','#settings/account/signin')]
 return []
store.HH_MORE[:]=[('signin','Sign-in to this portal',_signin)]
# 1.249.0: failures that keep coming back (hubstore/again.py, static/js/again.js, docs/problems-that-come-back.md): owners, security admins and auditors
# read them; making a task, leaving and joining are owners'. An agent's key reads those of a project it may read, and changes nothing.
ADMIN={f.__name__:f for f in (hub_health,hub_health_fix,hub_health_leave,store.again_list,store.again_get,store.again_task,store.again_set,store.again_join)}
DEVICE={'again_known':store.again_known}
UNAUDITED=('hub_health','again_list','again_get','again_known')

# ---- a person on their own page ------------------------------------------------------------------------------------------------------------
def me_health(device_id: str):
 """What is wrong with your own computers and keys: an older client, work that waits for one that is off, a save that failed, a key that runs out."""
 return store.health_mine(store.sso_me(device_id)['user'])
def me_again_list(device_id: str,project_id: str=''):
 """The failures that keep coming back in the projects you maintain (project_id: in one of them), as again_list in the portal."""
 return store.me_again_list_of(device_id,project_id)
def me_again_get(device_id: str,id: str):
 """One problem that keeps coming back in a project you maintain: the message, its runs, what usually helps, and the words for a task about it."""
 return store.me_again_get_of(device_id,id)
def me_again_task(device_id: str,id: str,title: str,detail: str='',priority: int=2):
 """Put a task on the board about a problem that keeps coming back in a project you maintain. The board's own rules on who adds tasks hold."""
 return store.me_again_task_of(device_id,id,title,detail,priority)
PERSON={f.__name__:f for f in (me_health,me_again_list,me_again_get,me_again_task)}
PERSON_READS={'me_health','me_again_list','me_again_get'}
