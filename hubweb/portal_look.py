"""Portal look, one hub-wide setting: 'animated' (the animations and graphs in static/ui/, the default) or 'classic' (the portal as it was before them).
Chosen in first-run setup (hubweb/first_run.py, step 'look') or later with the Look switch in the portal sidebar (static/js/look.js).
"/" always serves the same static/index.html, because the deploy check compares it byte for byte with a staging copy of the live database;
static/js/look.js asks for the look and adds the static/ui/ layers only when it is 'animated'. /classic serves the same page without look.js
and the Look switch (classic_page), made from static/index.html on each request since hub 1.37.0, so it shows every panel the main page has
and can no longer fall behind it; it replaced the hand-kept static/classic.html. Stored in login_secrets; no new table."""
import re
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
CLASSIC_DROP=('<script src="static/js/look.js" defer></script>','<button id="look-toggle" class="ghost sm" type="button" hidden>Look · Animated</button>')
def classic_page(html):
 """The classic view (/classic) made from the main page: the same page without look.js, so the static/ui/ layers are never added, and without
 the Look switch, which only look.js runs. Raises when static/index.html no longer holds either piece exactly once (a test checks it)."""
 for part in CLASSIC_DROP:
  if html.count(part)!=1: raise RuntimeError('static/index.html changed: the classic view cannot be made from it ('+part[:40]+')')
  html=html.replace(part,'')
 return re.sub(r'<!-- Portal look \(hubweb/portal_look\.py\)[^>]*-->\n?','',html,count=1)   # the note about look.js, if it is still there
