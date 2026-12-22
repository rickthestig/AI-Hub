"""Automation windows that say what they mean (hub 1.200.0; UX-SAFETY in docs/orchestration-roadmap.md; hubstore/automation_control.py): an
exact 23:59 end stays 23:59 and differs from the end of the day (24:00); a window named by its time zone follows local time through a clock
change while a fixed offset does not; the next three windows are listed; an unknown zone name is refused with a reason."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import calendar
import store
from hubstore import automation_control as ac
__all__=['WindowSafetyTests']

def utc(y,m,d,hh,mm=0): return calendar.timegm((y,m,d,hh,mm,0))


class WindowSafetyTests(unittest.TestCase):
 def setUp(self):
  self.p=store.create_project('Windows '+tag())['id']
  self.addCleanup(self.drop)
 def drop(self):
  with store.connect() as c: c.execute('DELETE FROM ac_policies WHERE project=?',(self.p,))
 def test_an_exact_end_round_trips_and_differs_from_the_end_of_the_day(self):
  for end in ('23:59','24:00'):
   store.control_set(self.p,{'window':{'days':[0,1,2,3,4,5,6],'start':'09:00','end':end,'tz_minutes':0}})
   self.assertEqual(store.control_get(self.p)['policy']['window']['end'],end)
  late=utc(2026,12,22,23,59,)+30   # 23:59:30 UTC
  inside_exact=ac._in_window(dict(days=list(range(7)),start='09:00',end='23:59',tz_minutes=0),late)[0]
  inside_eod=ac._in_window(dict(days=list(range(7)),start='09:00',end='24:00',tz_minutes=0),late)[0]
  self.assertEqual((inside_exact,inside_eod),(False,True))
 def test_a_named_zone_follows_the_clock_change_and_a_fixed_offset_does_not(self):
  if ac._zone('America/Chicago') is None: self.skipTest('no time zone data on this computer')
  named=dict(days=list(range(7)),start='09:00',end='17:00',tz_minutes=-360,tz='America/Chicago')
  fixed=dict(days=list(range(7)),start='09:00',end='17:00',tz_minutes=-360)
  summer=utc(2026,7,15,14,30)   # 09:30 in Chicago (CDT, UTC-5); 08:30 at a fixed UTC-6
  self.assertTrue(ac._in_window(named,summer)[0])
  self.assertFalse(ac._in_window(fixed,summer)[0])
  winter=utc(2026,12,15,15,30)   # 09:30 in Chicago (CST, UTC-6), the same for both
  self.assertTrue(ac._in_window(named,winter)[0]) ; self.assertTrue(ac._in_window(fixed,winter)[0])
  store.control_set(self.p,{'window':named})
  d=store.control_dry_run(self.p,at=winter)
  self.assertEqual((d['window']['zone'],d['window']['follows']),('America/Chicago','local time'))
  nxt=d['window']['next']
  self.assertEqual(len(nxt),3)
  self.assertTrue(nxt[0]['open_now'])
  self.assertEqual((nxt[1]['opens'],nxt[1]['closes']),(utc(2026,12,16,15,0),utc(2026,12,16,23,0)))
 def test_an_overnight_window_lists_its_openings_in_order(self):
  w=dict(days=[4],start='22:00',end='02:00',tz_minutes=0)   # Friday night into Saturday
  got=ac.window_next(w,utc(2026,12,21,12),n=2)   # from a Monday
  self.assertEqual([(g['opens'],g['closes']) for g in got],[(utc(2026,12,25,22),utc(2026,12,26,2)),(utc(2027,1,1,22),utc(2027,1,2,2))])
 def test_a_bad_zone_is_refused_with_a_reason(self):
  with self.assertRaisesRegex(ValueError,'time zone'):
   store.control_set(self.p,{'window':{'days':[0],'start':'09:00','end':'17:00','tz_minutes':0,'tz':'Mars/Olympus'}})
  with self.assertRaisesRegex(ValueError,'time zone name'):
   store.control_set(self.p,{'window':{'days':[0],'start':'09:00','end':'17:00','tz_minutes':0,'tz':'../etc/passwd'}})
