"""The address behind a calendar feed (hub 1.255.0; hubstore/calendar_feed.py says what is in it, docs/week.md).

  GET /remote/calendar/<token>.ics      what runs next as a calendar (HEAD answers too)

Behind every proxy the hub ships, /remote/X goes to /api/X without the proxy's own sign-in, as for a share link. A path of its own in the Guard
(server.py): only the token opens it, never the portal's web token, a session or a key, and the token opens nothing else. A wrong, replaced or
turned-off address gets a plain 404 and is recorded as refused (capped per address, never with the token); a reading is not recorded, only when the
last one was."""
import sqlite3
from starlette.concurrency import run_in_threadpool
from starlette.responses import Response
from starlette.routing import Route
import store
from hubweb import audit_web

PATH='/api/calendar/{name}'
DIRECT='/remote/calendar/{name}'   # a hub with no proxy in front gets the proxies' path as is
HEADERS={'Cache-Control':'no-store','Referrer-Policy':'no-referrer','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','X-Robots-Tag':'noindex, nofollow, noarchive',
 'Content-Security-Policy':"default-src 'none'; sandbox",'Cross-Origin-Resource-Policy':'same-origin'}
def is_calendar(path): return path.startswith(('/api/calendar/','/remote/calendar/'))

async def feed(request):
 call=audit_web.of(request.scope); name=request.path_params.get('name','')
 try: text=await run_in_threadpool(store.calendar_text,name[:-4] if name.endswith('.ics') else '')
 except sqlite3.OperationalError as e:
  status,_why,_=store.db_answer(e,'a calendar feed','The hub is busy. Try again in a moment.')
  return Response('The hub is busy. Try again later.\n',status_code=status,media_type='text/plain',headers=dict(HEADERS,**{'Retry-After':'300'}))
 if text is None:
  audit_web.note(request,'calendar_feed_read','Calendar feed',kind='sign-in'); audit_web.refuse(request,'Unknown, replaced or turned-off calendar address')
  return Response('This calendar address is not active.\n',status_code=404,media_type='text/plain',headers=HEADERS)
 if call: call.throttle=False; call.handled=True   # a reading: only when the last one was is kept, on the feed
 return Response(text.encode('utf-8','replace'),media_type='text/calendar; charset=utf-8',headers=dict(HEADERS,**{'Content-Disposition':'inline; filename="what-runs-next.ics"'}))

ROUTES=[Route(PATH,feed,methods=['GET']),Route(DIRECT,feed,methods=['GET'])]
