"""Portal look, one hub-wide setting: 'animated' (the animations and graphs in static/ui/, the default) or 'classic' (the portal as it was before them).
Chosen in first-run setup (hubweb/first_run.py, step 'look') or later with the Look switch in the portal sidebar (static/js/look.js).
"/" always serves the same static/index.html, because the deploy check compares it byte for byte with a staging copy of the live database;
static/js/look.js asks for the look and adds the static/ui/ layers only when it is 'animated'. static/classic.html, served at /classic,
is the saved pre-animation page itself (a frozen copy of the rev 119 portal). Stored in login_secrets; no new table."""
from hubweb import login_creds as lc
LOOKS=('animated','classic')
DEFAULT='animated'
def get():
 look=(lc._get('portal_look') or {}).get('look')
 return look if look in LOOKS else DEFAULT
def portal_look():
 """The hub's portal look and the choices."""
 return dict(look=get(),looks=list(LOOKS))
def portal_look_set(look):
 """Admin: set the portal look for every browser that opens this hub."""
 if look not in LOOKS: raise ValueError('Choose animated or classic')
 lc._put('portal_look',{'look':look})
 return portal_look()
OPS={'portal_look':portal_look,'portal_look_set':portal_look_set}
