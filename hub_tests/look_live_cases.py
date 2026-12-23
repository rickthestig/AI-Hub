"""Hub 1.258.1: faults found by looking at the live hub (Home, Status, Talk). A connected app is only listed under What is wrong when its renewal ran out or was
refused, read here through the real OAuth store; the newest decisions say when there are more; the same excerpt is one source; the style rules that let one
part of a page lie over another. portal_tests/look_live_test.js and the tests of each script do the pages."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import base64, hashlib, json, os, re, secrets, shutil as _shutil, subprocess, time, unittest, urllib.parse
from pathlib import Path
import store
from hubstore import approvals as ap, hub_answers as ha, work_log as wl
from hubweb import oauth_store as o
from hub_tests.answers_cases import _Ask, _files
from hub_tests.hub_health_cases import clean, look, one, sql
__all__=['AppsThatRenewTests','LookLiveHubTests','LookLiveAskTests','LookLivePageTests','LookLiveStyleTests']
ROOT=Path(__file__).resolve().parents[1]; DAY=86400; CB='https://claude.ai/api/mcp/auth_callback'

class AppsThatRenewTests(unittest.TestCase):
 def setUp(self):
  self.clean(); self.addCleanup(self.clean); self.t=tag(); self.now=time.time(); self.addCleanup(self.drop); self.client=o.get_client(o.register_client(dict(client_name='Pilot '+self.t,redirect_uris=[CB]))['client_id'])
 def clean(self):
  clean()
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='hh_refused'")
 def drop(self):
  for (k,) in sql('SELECT token_id FROM oauth_grants WHERE client_id=?',self.client['client_id']): store.tokens_revoke(k)
  with store.connect() as c:
   for t in ('oauth_grants','oauth_clients'): c.execute(f'DELETE FROM {t} WHERE client_id=?',(self.client['client_id'],))
 def connect_app(self,person=''):
  """An app connected as Claude does it: request, approval, code, tokens. -> (its key's id, its tokens)."""
  v=secrets.token_urlsafe(48); challenge=base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b'=').decode(); was={k for (k,) in sql('SELECT token_id FROM oauth_grants')}
  rid,_=o.begin_request(dict(client_id=self.client['client_id'],redirect_uri=CB,response_type='code',code_challenge=challenge,code_challenge_method='S256'))
  code=urllib.parse.parse_qs(urllib.parse.urlsplit(o.approve(rid,person)).query)['code'][0]; got=o.exchange_code(self.client,code,CB,v)
  [k]={k for (k,) in sql('SELECT token_id FROM oauth_grants')}-was; self.used(k); return k,got
 def used(self,k,ago=0):
  with store.connect() as c: c.execute('UPDATE tokens SET last_seen=? WHERE id=?',(self.now-ago,k))
 def renews(self,k,until):
  with store.connect() as c: c.execute('UPDATE oauth_grants SET refresh_expires=? WHERE token_id=?',(until,k))
 def test_an_app_that_renews_by_itself_is_no_problem(self):
  k,got=self.connect_app(); self.assertLess(sql('SELECT expires FROM tokens WHERE id=?',k)[0][0],self.now+2*3600); self.assertIsNone(one('key-ends:'+k))   # its access token is of one hour
  with store.connect() as c: c.execute('UPDATE tokens SET expires=? WHERE id=?',(self.now-5*3600,k))
  self.assertIsNone(one('key-ends:'+k))   # a quiet afternoon
  again=o.refresh_token(self.client,got['refresh_token']); self.assertEqual(store.token_auth(again['access_token'])[0],k); self.assertIsNone(one('key-ends:'+k))
 def test_it_warns_before_the_renewal_runs_out_and_after(self):
  k,got=self.connect_app(); self.used(k,27*DAY); self.renews(k,self.now+3*DAY+60); p=one('key-ends:'+k)
  self.assertEqual((p['title'],p['computer']),(f'The app Pilot {self.t} stops working in 3 days',None)); self.assertIn('Use it once before then',p['steps'])
  self.used(k,32*DAY); self.renews(k,self.now-2*DAY); p=one('key-ends:'+k); self.assertIn('stopped working',p['title']); self.assertEqual(p['steps'],'Connect the app again.')   # quiet for more than 30 days: it is just what happened to it
  with self.assertRaisesRegex(o.OAuthError,'expired'): o.refresh_token(self.client,got['refresh_token'])
  self.assertEqual(sql('SELECT 1 FROM tokens WHERE id=?',k),[]); [p]=[p for p in look()['problems'] if p['id']=='key-ends:'+k]; self.assertIn('stopped working',p['title']); self.assertIn('30 days',p['detail'])
  self.connect_app(); self.assertIsNone(one('key-ends:'+k))   # connected again
 def test_it_says_when_the_renewal_was_refused(self):
  k,got=self.connect_app(); o.refresh_token(self.client,got['refresh_token'])
  with self.assertRaisesRegex(o.OAuthError,'reused'): o.refresh_token(self.client,got['refresh_token'])
  p=one('key-ends:'+k); self.assertIn('stopped working',p['title']); self.assertIn('a second time',p['detail']); self.assertAlmostEqual(p['since'],time.time(),delta=60)
  store.health_tick(self.now+2*DAY); self.assertTrue(one('key-ends:'+k)); store.health_tick(self.now+8*DAY); self.assertEqual(sql("SELECT value FROM meta WHERE key='hh_refused'"),[('[]',)]); self.assertIsNone(one('key-ends:'+k))
 def test_the_longest_life_of_apps_still_counts(self):
  k,_=self.connect_app()
  with store.connect() as c: c.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('key_hygiene',?)",(json.dumps(dict(app_max_days=30,since=self.now-25*DAY)),)); c.execute('UPDATE tokens SET created=? WHERE id=?',(self.now-90*DAY,k))
  self.addCleanup(self._life_off); p=one('key-ends:'+k); self.assertIn('stops working in',p['title']); self.assertEqual(p['steps'],'Connect the app again.')   # using it does not help here
 def _life_off(self):
  with store.connect() as c: c.execute("DELETE FROM meta WHERE key='key_hygiene'")
 def test_one_you_disconnected_is_not_a_problem(self):
  k,got=self.connect_app(); store.tokens_revoke(k)
  with self.assertRaises(o.OAuthError): o.refresh_token(self.client,got['refresh_token'])
  self.assertIsNone(one('key-ends:'+k))
 def test_a_person_sees_their_own_app_only(self):
  u,w='u1'+self.t,'u2'+self.t
  def gone():
   with store.connect() as c: c.execute('DELETE FROM users WHERE id IN (?,?)',(u,w)); c.execute('DELETE FROM token_users WHERE user IN (?,?)',(u,w))
  self.addCleanup(gone)
  with store.connect() as c: c.executemany("INSERT INTO users(id,name,role,created) VALUES(?,?,'member',?)",[(x,x,self.now) for x in (u,w)])
  k,got=self.connect_app(u); mine=lambda who: [p['id'] for p in store.health_mine(who)['problems']]; self.assertEqual(mine(u),[]); o.refresh_token(self.client,got['refresh_token'])
  with self.assertRaises(o.OAuthError): o.refresh_token(self.client,got['refresh_token'])
  self.assertEqual((mine(u),mine(w)),(['key-ends:'+k],[])); self.assertTrue(one('key-ends:'+k))

class LookLiveHubTests(unittest.TestCase):
 def test_the_newest_decisions_say_that_there_are_more(self):
  old=sql('SELECT id FROM approval_decisions'); t=tag()
  def back():
   with store.connect() as c: c.execute('DELETE FROM approval_decisions WHERE item=?',('x:'+t,))
  self.addCleanup(back); many=lambda n: [(time.time(),'removal','',f'x:{t}','remove','a','b','approved')]*n
  def add(n):
   with store.connect() as c: c.executemany('INSERT INTO approval_decisions(at,kind,project,item,what,asked_by,decided_by,decision) VALUES(?,?,?,?,?,?,?,?)',many(n))
  if len(old)<ap.DECISIONS_SHOWN: add(ap.DECISIONS_SHOWN-len(old)); self.assertFalse(store.approvals_inbox()['decided_more'])
  add(1); got=store.approvals_inbox(); self.assertEqual((len(got['decided']),got['decided_more']),(ap.DECISIONS_SHOWN,True))
 def test_two_files_of_one_name_are_told_apart(self):
  self.assertEqual(wl.wl_title('Say it',changed=['README.md','docs/README.md','src/a.py']),'Say it: changed README.md, docs/README.md, a.py'); self.assertEqual(wl.wl_title('T',added=['a/x.py'],changed=['b/x.py']),'T: changed b/x.py; added a/x.py')

class LookLiveAskTests(_Ask):
 def test_go_is_no_word_to_look_for(self):
  self.assertEqual([b for _,b in ha.ask_terms('Where do the backups go, and where have the backups gone?')],['backup'])
  store.memory_save(self.a,'Loop','got=store.read() and it is gone'); store.memory_save(self.a,'Copies',f'The {self.w} lie on the second disk.'); self.assertEqual(self.found(f'Where do the {self.w} go?'),[('memory','Copies')])
 def test_saves_with_the_same_excerpt_are_one_source(self):
  for i in range(3): _files(self.a,summary=f'The {self.w} moved. '+'It took all day. '*40+f'Part {i} of 3',files={f'{i}.txt':'x'})
  _files(self.a,summary=f'Another {self.w} came',files={'z.txt':'x'}); got=self.found(self.w); self.assertEqual(sorted(got),[('save','Revision 3'),('save','Revision 4')])   # the newest of the three, and room for the other

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class LookLivePageTests(unittest.TestCase):
 def test_the_pages(self):
  """portal_tests/look_live_test.js: Waiting for you says one thing once. The other pages' tests are run by their own classes."""
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'look_live_test.js')],capture_output=True,text=True,timeout=120,env=dict(os.environ,TZ='UTC')); self.assertEqual(r.returncode,0,r.stdout+r.stderr); self.assertIn('look live: ok',r.stdout)

class LookLiveStyleTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.css=re.sub(r'/\*.*?\*/','',(ROOT/'static'/'style.css').read_text('utf-8'),flags=re.S)
 def test_the_approvals_row_wraps_by_the_room_of_its_list(self):
  self.assertIn('.approvals-widget-list{container-type:inline-size}',self.css); self.assertRegex(self.css,r'@container \(max-width:560px\)\{\.approvals-widget-row\{flex-wrap:wrap\}\.approvals-widget-open\{flex-basis:100%\}'); self.assertNotRegex(self.css,r'@media \(max-width:760px\)\{\.approvals-widget-row')
 def test_the_bar_of_an_arranged_widget_has_a_place_and_a_ground_of_its_own(self):
  self.assertIn('.widgets-grid.is-arranging>.widget-slot{padding-top:var(--grip)}',self.css); self.assertIn('height:calc(var(--wh) + var(--s5) + var(--grip))',self.css); self.assertRegex(self.css,r'\.widget-grip,\.widget-more\{[^}]*min-height:var\(--grip\)')
  [hover]=re.findall(r'\.widget-grip:hover,\.widget-more:hover\{([^}]*)\}',self.css); self.assertIn('var(--surface-2',hover)   # a solid colour under the soft one
  self.assertLess(self.css.index('.is-free.is-arranging>.has-height{'),self.css.index('.is-free.is-one>.has-height{height:auto}'))   # one column: as tall as it is
 def test_the_buttons_under_an_arranged_home_are_below_the_last_widget(self): self.assertRegex(self.css,r'\.widgets-grid\.is-free~\.widgets-bar\{position:relative;z-index:1;margin-top:var\(--s2\)\}')
 def test_a_message_stands_below_the_buttons_of_an_open_question(self): self.assertRegex(self.css,r'\.ask-dialog>\.toasts\{position:static;')
 def test_the_cards_of_agents_do_not_restyle_the_portals_questions(self):
  """static/js/ask.js and static/js/agent-asks.js use the same class names: each has one rule, and the card's say .ask-card."""
  for name in ('ask-option','ask-body','ask-text','ask-label'): self.assertLessEqual(len(re.findall(r'(?:^|[}\n])\s*\.'+name+r'\{',self.css)),1,name)
  self.assertIn('.ask-option{display:flex;align-items:flex-start;gap:var(--s2);margin:0;padding:10px 12px;',self.css); self.assertNotRegex(self.css,r'\.ask-option\{[^}]*padding:(?:6px|10px) 0')
 def test_the_days_of_the_week_are_no_white_strips_on_a_see_through_pop_up(self): self.assertRegex(self.css,r':root:is\(\[data-glass=light\],\[data-glass=medium\],\[data-glass=strong\]\) \.week-day>h3\{position:static;background:none\}')
