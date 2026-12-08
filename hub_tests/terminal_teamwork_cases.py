"""Locks and the scratchpad from a terminal (client aihub-1.30.0, hub 1.69.0): `aihub.py lock`, `unlock`, `locks` and `scratchpad` run as a
person would type them, through the program's own command line, against a live hub. They use the hub's lock and scratchpad calls, so a lock
taken in a terminal blocks another key, a push names the lock it touched, an intent shows up in another computer's check, and the hub's
permissions hold: a read-only key reads but cannot lock or post, and on a hub for more than one person a key reaches only its person's projects.
TerminalTeamworkTests is copied onto EndToEnd (one live server, the real client over HTTP) in test_hub.py."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import contextlib
import io
from unittest.mock import patch
import store
from hub_tests.teamwork_users_cases import single
__all__=['TerminalTeamworkTests']
HERE=Path(__file__).resolve().parents[1]

class TerminalTeamworkTests:
 """Mixin for EndToEnd: folder a is this test's own key (the owner's computer), folder b a second key."""
 def _cmd(self,folder,*argv):
  """(printed text, exit status) of `aihub.py ARGV` run in folder."""
  out=io.StringIO(); code=0; os.chdir(folder); self.addCleanup(os.chdir,HERE)
  with contextlib.redirect_stdout(out),patch.object(sys,'argv',['aihub.py',*argv]):
   try: client.main()
   except SystemExit as e: code=e.code
  return out.getvalue(),code
 def _key(self,label,person=''):
  key=store.tokens_create(label+' '+tag(),person)
  cfg=Path(tempfile.mkdtemp())/'config.json'; cfg.write_text(json.dumps({'url':f'http://127.0.0.1:{self.port}','token':key['token']}))
  return key,cfg
 @contextlib.contextmanager
 def _as(self,cfg):
  old=client.CONFIG; client.CONFIG=cfg
  try: yield
  finally: client.CONFIG=old
 def _start(self):
  (self.a/'src').mkdir(); (self.a/'src'/'app.py').write_text('def main():\n    return 1\n')
  (self.a/'README.md').write_text('# Demo\n\n## Usage\n\nRun it.\n\n## Notes\n\nNone.\n')
  client.push(self.a,'start')
 def test_terminal_locks_through_the_command_line(self):
  self._start(); other,cfg=self._key('Second computer')
  out,code=self._cmd(self.a/'src','lock','app.py','--note','renaming main','--minutes','30')
  self.assertEqual(code,0,out); self.assertIn('Locked src/app.py until',out)
  out,code=self._cmd(self.a,'lock','README.md','--heading','## Usage')
  self.assertEqual(code,0,out); self.assertIn('Locked README.md lines 3-6 (## Usage)',out)
  [sec]=[l for l in store.locks_list(self.project)['locks'] if l['kind']=='section']
  self.assertEqual((sec['start_line'],sec['end_line'],sec['holder']['agent'],sec['holder']['session']),(3,6,'terminal',''))
  out,_=self._cmd(self.a,'locks')
  self.assertIn('* src/app.py  held by e2e, terminal, until',out); self.assertIn('    renaming main',out); self.assertIn('* README.md lines 3-6',out)
  # The second computer's key is someone else to the hub: its lock is refused, and the answer names the holder and the note (exit 3).
  with self._as(cfg):
   client.pull(self.b)
   out,code=self._cmd(self.b,'lock','src/app.py','README.md:7-9')
   self.assertEqual(code,3,out); self.assertIn('src/app.py: held by e2e, terminal, until',out); self.assertIn(': renaming main',out)
   self.assertEqual([l['holder']['label'] for l in store.locks_list(self.project)['locks']].count(other['label']),0)   # all or nothing
   out,code=self._cmd(self.b,'locks','--mine'); self.assertIn('No lock of yours',out)
   out,code=self._cmd(self.b,'unlock'); self.assertIn('No lock of yours was released',out)
   # Its push touches the lock (single-user hubs warn): the push names the path and the holder.
   (self.b/'src'/'app.py').write_text('def main():\n    return 2\n')
   out=io.StringIO()
   with contextlib.redirect_stdout(out): client.push(self.b,'two')
   self.assertIn('Saved checkpoint 2',out.getvalue())
   self.assertIn('Warning: Touches a lock held by someone else: src/app.py is locked by e2e',out.getvalue())
  # This computer's own push is the lock's holder (the same key, no session on either side): no warning, and the lock is renewed.
  client.sync(self.a); (self.a/'README.md').write_text('# Demo\n\n## Usage\n\nRun it twice.\n\n## Notes\n\nNone.\n')
  out=io.StringIO()
  with contextlib.redirect_stdout(out): client.push(self.a,'usage')
  self.assertNotIn('Touches a lock',out.getvalue())
  out,_=self._cmd(self.a/'src','unlock','app.py'); self.assertIn('Released 1 lock:',out)
  out,_=self._cmd(self.a,'unlock'); self.assertIn('Released 1 lock:',out)
  self.assertEqual(store.locks_list(self.project)['locks'],[])
  out,_=self._cmd(self.a,'locks','--ended','--json')
  self.assertEqual({l['state'] for l in json.loads(out)['locks']},{'released'})
 def test_terminal_scratchpad_through_the_command_line(self):
  self._start(); other,cfg=self._key('Second computer')
  out,code=self._cmd(self.a,'scratchpad','intent','src/app.py','-m','renaming main to run')
  self.assertEqual(code,0,out); self.assertIn('on revision 1',out)
  [intent]=store.scratchpad_read(self.project)['entries']
  self.assertEqual((intent['kind'],intent['state'],intent['paths'],intent['author']['agent']),('intent','open',[{'path':'src/app.py'}],'terminal'))
  with self._as(cfg):
   client.pull(self.b); (self.b/'src'/'app.py').write_text('def main():\n    return 3\n')
   out,code=self._cmd(self.b,'scratchpad','check')   # the files changed in folder b, against its revision
   self.assertEqual(code,3,out); self.assertIn('Verdict: conflict',out); self.assertIn(f"intends to change src/app.py (intent {intent['id']})",out)
   out,code=self._cmd(self.b,'scratchpad','question','src/app.py','-m','Can I change the return value first?')
   self.assertEqual(code,0,out); self.assertIn(f"intent {intent['id']} by e2e",out)   # posting about the same path shows the intent in the way
   question=next(e for e in store.scratchpad_read(self.project)['entries'] if e['kind']=='question')
   out,_=self._cmd(self.b,'scratchpad','check','README.md'); self.assertIn('Verdict: clear',out)
  out,_=self._cmd(self.a,'scratchpad','--open')
  self.assertIn(f"{question['id']}",out); self.assertIn('question (open)',out); self.assertIn('Can I change the return value first?',out)
  self.assertIn('Second computer',out); self.assertLess(out.index(intent['id']),out.index(question['id']))
  out,_=self._cmd(self.a,'scratchpad','answer',question['id'],'-m','Yes, go ahead.')
  self.assertEqual(next(e for e in store.scratchpad_read(self.project)['entries'] if e['id']==question['id'])['state'],'answered')
  out,_=self._cmd(self.a,'scratchpad','done','-m','renamed')
  self.assertIn(f"Closed 1 intent of yours: {intent['id']}",out)
  out,_=self._cmd(self.a,'scratchpad','--open'); self.assertIn('Nothing on the scratchpad',out)
  with self._as(cfg):
   out,code=self._cmd(self.b,'scratchpad','check'); self.assertEqual(code,0,out); self.assertIn('Verdict: clear',out)
 def test_terminal_commands_follow_the_hubs_permissions(self):
  self._start()
  ro,ro_cfg=self._key('Read-only computer'); store.key_policy(ro['id'],True,False)
  with self._as(ro_cfg):
   out,code=self._cmd(self.a,'locks'); self.assertEqual(code,0,out)
   out,code=self._cmd(self.a,'scratchpad'); self.assertEqual(code,0,out)
   for argv in (('lock','README.md'),('unlock',),('scratchpad','note','-m','hello')):
    with self.assertRaises(RuntimeError,msg=argv): self._cmd(self.a,*argv)
  self.assertEqual(store.locks_list(self.project)['locks'],[]); self.assertEqual(store.scratchpad_read(self.project)['entries'],[])
  # A hub for more than one person: a key reaches only its person's projects, and the project's role decides what it may do there.
  store.hub_mode_set('multi'); self.addCleanup(single)
  person=store.person_add('Terminal tester '+tag(),'member'); key,cfg=self._key('Tester laptop',person['id'])
  with self._as(cfg):
   for argv in (('locks','--project',self.project),('scratchpad','--project',self.project),('lock','--project',self.project,'README.md')):
    with self.assertRaises(RuntimeError,msg=argv): self._cmd(self.a,*argv)
   store.project_member_set(self.project,person['id'],'viewer')
   out,code=self._cmd(self.a,'locks','--project',self.project); self.assertEqual(code,0,out)
   with self.assertRaises(RuntimeError): self._cmd(self.a,'lock','--project',self.project,'README.md')
   store.project_member_set(self.project,person['id'],'member')
   out,code=self._cmd(self.a,'lock','--project',self.project,'README.md','--session','tester-1')
   self.assertEqual(code,0,out); self.assertIn('Locked README.md until',out)
  [lock]=store.locks_list(self.project)['locks']
  self.assertEqual((lock['holder']['user'],lock['holder']['session']),(person['id'],'tester-1'))
