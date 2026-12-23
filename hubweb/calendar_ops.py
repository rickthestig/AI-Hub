"""The operations of the calendar feed (hub 1.255.0; hubstore/calendar_feed.py, static/js/calendar-feed.js, docs/week.md): owners', each their own feed
(server.py passes _actor; deny by default for the narrower admin roles). Making one, a new address and showing names ask for a fresh sign-in
(portal_login.STEPUP), since what they make opens without one. Turning it off never does."""
from hubstore import calendar_feed as cf
from hubstore.admins import _owner_actor

def _who(actor): _owner_actor(actor); return (actor or {}).get('user') or ''
def calendar_feed_get(_actor=None):
 """Admin (portal), owners: whether you have a calendar address, whether it shows names, and when it was last read. Never the address."""
 return cf.calendar_feed_of(_who(_actor))
def calendar_feed_make(names: bool=False,tz: str='',utc_offset: int | None=None,_actor=None):
 """Admin (portal), owners: make your calendar address (fresh sign-in): what runs in the next 14 days, for a calendar app. It opens without a sign-in, so
 its events say only what kind of thing runs and when; names true: also the names of routines, flows, scheduled tests and projects. tz (else utc_offset,
 minutes east of UTC) says where a day begins. The answer holds the path once (remote/calendar/<token>.ics)."""
 return cf.calendar_feed_make_of(_who(_actor),names,tz,utc_offset)
def calendar_feed_renew(_actor=None):
 """Admin (portal), owners: a new address for your calendar feed (fresh sign-in). The old one stops now."""
 return cf.calendar_feed_renew_of(_who(_actor))
def calendar_feed_names(names: bool,_actor=None):
 """Admin (portal), owners: show the names of routines, flows, scheduled tests and projects in your calendar feed, or only what kind of thing runs (fresh sign-in)."""
 return cf.calendar_feed_names_of(_who(_actor),names)
def calendar_feed_off(_actor=None):
 """Admin (portal), owners: turn your calendar feed off. The address stops now and for good."""
 return cf.calendar_feed_off_of(_who(_actor))
ADMIN={f.__name__:f for f in (calendar_feed_get,calendar_feed_make,calendar_feed_renew,calendar_feed_names,calendar_feed_off)}
UNAUDITED=('calendar_feed_get',)
