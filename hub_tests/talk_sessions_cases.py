"""Hub 1.337.0 and client aihub-1.107.0: conversations with agents that began at a computer, in Talk (hubstore/talk_sessions.py, hubweb/talk_line.py, hubweb/session_ops.py,
docs/talk-with-an-agent.md): found, read, answered and closed by the person whose they are and nobody else, with the files each turn really saved; nothing said in one is
written down, and why one takes no reply is said."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import os, re, shutil, subprocess, sys, time, unittest, unittest.mock
from pathlib import Path
import store
from hubstore import talk_sessions as ts
from hubweb import find_line as fl, find_web, session_ops, talk_line as tl
from hub_tests.talk_cases import _Base, _clear, _computer, _sql
__all__=['TalkSessionsTests','TalkSessionsPeopleTests','TalkSessionsPageTests','TalkSessionsRealClaudeTests']
ROOT=Path(__file__).resolve().parents[1]; A=ts.ts_mark('claude','s-one'); B=ts.ts_mark('codex','s-two')
def forget():
 for x in (fl.ASKS,fl.HEARD,fl.CALLS,fl.WHAT,tl.KEPT,tl.JOBS,ts._TASKS): x.clear()
def _wipe():
 with store.connect() as c:
  for t in ('talk_on','talk_closed','save_sessions','agent_status','agent_results'): c.execute('DELETE FROM '+t)
def row(mark=A,agent='claude',**o): return dict(dict(agent=agent,mark=mark,title='Research on routers',folder='lab',at=round(time.time()-60),messages=1,line='What do we know?',project=''),**o)
def turn(said,answer,ago=60,**o): n=time.time(); return dict(dict(at=n-ago,end=n-ago+5,said=said,answer=answer,saves=[]),**o)
def said(*turns,**o): return dict(dict(agent='claude',title='Research on routers',folder='lab',project='',state='closed',turns=list(turns),more=False,part=False,stamp='st1',now=time.time()),**o)
class _Line:
 """A computer that a test plays: what it lists, and what was said."""
 def wait(self,pc,talks=True,find=False):
  with unittest.mock.patch.object(find_web,'WAIT',0.02): r=self.http.post('/api/find-line/wait',headers=pc['auth'],json=dict(find=find,talks=talks))
  self.assertEqual(r.status_code,200,r.text); return r.json()['asks']
 def serve(self,pc,rows=(),talk=None,words=None):
  """Answer all that is asked of this computer now."""
  asks=self.wait(pc)
  for a in asks:
   got=dict(rows=list((words or ()) if a.get('words') else rows),all=True,now=time.time()) if a['kind']=='talks' else talk or dict(gone=True)
   r=self.http.post('/api/find-line/answer/'+a['id'],headers=pc['auth'],json=got); self.assertEqual((r.status_code,r.json()['wanted']),(200,True),r.text)
  return asks
 def ready(self,pc): forget(); self.wait(pc)
 def rows(self,pc,rows,auth=None,op='session_list',**k):
  tl.KEPT.clear(); self.call(op,auth,**k); self.serve(pc,rows); return self.call(op,auth,**k)['rows']
 def open(self,pc,id,talk,auth=None,op='session_get'):
  for k in [k for k in tl.KEPT if k[1]=='talk']: del tl.KEPT[k]
  self.call(op,auth,id=id); self.serve(pc,talk=talk); return self.call(op,auth,id=id)

class TalkSessionsTests(_Line,_Base):
 def setUp(self):
  super().setUp(); _wipe(); self.addCleanup(_wipe); self.addCleanup(forget); self.pc2=_computer('lab-'+self.t,client='aihub-1.107.0'); self.addCleanup(store.tokens_revoke,self.pc2['id']); self.k=self.pc2; self.ready(self.k); self.cs=ts.ts_id(self.k['pc'],A)
 def report(self,session='s-one',agent='claude',auth=None,**o): return self.call('agent_status_report',auth or self.k['auth'],agent=agent,session=session,**dict(dict(state='stopped',folder='lab',task='Look into routers',result='Three makers matter.'),**o))
 def test_every_ongoing_one_shows_however_short_and_is_found(self):
  first=self.call('session_list'); self.assertEqual((first['rows'],first['waiting']),([],True)); self.serve(self.k,[row(messages=1),row(B,'codex',title='Logs',line='count them')])
  got=self.call('session_list'); self.assertEqual({(r['id'],r['agent'],r['title'],r['computer']) for r in got['rows']},{(self.cs,'claude','Research on routers','lab-'+self.t),(ts.ts_id(self.k['pc'],B),'codex','Logs','lab-'+self.t)}); self.assertFalse(got['waiting'])
  self.assertEqual([r['title'] for r in self.call('session_list',q='LOGS')['rows']],['Logs']); self.serve(self.k,words=[row(line='zebra said once',messages=9)]); q=self.call('session_list',q='LOGS')
  self.assertEqual({r['title'] for r in q['rows']},{'Logs','Research on routers'},'a computer looks through what was said, the hub through the titles'); self.assertIn('zebra said once',[r['text'] for r in q['rows']])
  self.report(state='working'); [r]=[r for r in self.call('session_list')['rows'] if r['id']==self.cs]; self.assertEqual((r['state'],r['title']),('working','Research on routers'),'once, with what its agent reports now')
 def test_what_was_said_and_nothing_of_it_is_kept(self):
  self.rows(self.k,[row()]); g=self.call('session_get',id=self.cs); self.assertEqual((g['read'],g['waiting'],g['turns']),(False,True,[])); key='sk-ant-api03-'+'Ab1'*30
  self.serve(self.k,talk=said(turn('Which makers?\n\nBriefly','Three:\n- one '+key,steps=['I look first']),turn('And now?','Two wombats.',20))); g=self.call('session_get',id=self.cs)
  self.assertEqual([t['said'] for t in g['turns']],['Which makers?\n\nBriefly','And now?']); self.assertEqual(g['turns'][0]['steps'],['I look first']); self.assertIn('Three:\n- one ',g['turns'][0]['answer']); self.assertNotIn(key,json.dumps(g)); self.assertEqual((g['cannot'],g['busy'],g['state']),('',False,'closed'))
  self.assertEqual(self.call('session_get',id=self.cs,stamp=g['stamp']),dict(same=True,stamp=g['stamp']))
  with store.connect() as c:
   for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(): self.assertNotIn('wombats',repr([tuple(r) for r in c.execute(f'SELECT * FROM "{t}"')]) if 'fts' not in t and not t.startswith('search') else '',t)
  self.wait(self.k,talks=False); self.assertEqual(tl.KEPT,{}, 'switched off there: forgotten here'); g=self.call('session_get',_code=400,id=self.cs); self.assertIn('not on now',g['error'])
 def test_a_computer_with_another_clock(self):
  t=said(turn('a','b'),now=time.time()-7200); t['turns'][0]['at']-=7200; t['turns'][0]['end']-=7200; self.rows(self.k,[row()]); g=self.open(self.k,self.cs,t); self.assertLess(abs(g['turns'][0]['at']-(time.time()-60)),5)
 def test_a_reply_goes_on_in_it(self):
  self.rows(self.k,[row()]); self.open(self.k,self.cs,said(turn('Which makers?','Three.'))); s=self.call('talk_send',id=self.cs,message='Name them'); self.assertEqual(s['how'],'session'); self.assertRegex(s['id'],'^tk_')
  [w]=self.call('prompt_handoffs_poll',self.k['auth'])['waiting']; self.assertTrue(w['go_on']); self.assertEqual(w['prompt'],'Name them'); h=self.call('prompt_handoff_claim',self.k['auth'],handoff_id=w['id'],lease=True)
  self.assertEqual((h['talk']['session'],h['talk']['resume'],h['talk']['folder']),(dict(mark=A,agent='claude'),False,h['id'])); self.assertTrue(h['prompt'].endswith('Name them'))
  self.call('talk_report',self.k['auth'],handoff_id=h['id'],agent='claude',mark=A,copy=False); self.answer(h,'a, b, c',pc=self.k); g=self.call('talk_get',id=s['id']); self.assertEqual((g['session'],g['copied'],g['title'],g['turns'][0]['said'],g['turns'][0]['reply']),(self.cs,False,'Research on routers','Name them','a, b, c'))
  l=self.call('session_list'); self.assertEqual(l['rows'],[],'it shows once'); self.assertEqual(list(l['on']),[s['id']])
  n=self.call('talk_send',id=self.cs,message='And prices?'); self.assertEqual((n['id'],n['how']),(s['id'],'resume')); [w]=self.call('prompt_handoffs_poll',self.k['auth'])['waiting']; self.assertTrue(w['go_on']); h2=self.call('prompt_handoff_claim',self.k['auth'],handoff_id=w['id'],lease=True); self.assertEqual((h2['talk']['resume'],h2['talk']['folder']),(True,h['id'])); self.answer(h2,'Low',pc=self.k)
  s2=self.call('talk_send',id=s['id'],message='elsewhere',fresh=True,to=self.pc['pc'],agent='codex'); self.assertEqual(s2['how'],'fresh'); self.assertEqual(self.call('talk_get',id=s['id'])['session'],'')
 def test_a_copy_is_another_conversation(self):
  self.rows(self.k,[row()]); self.open(self.k,self.cs,said(turn('Which makers?','Three.'),state='open')); s=self.call('talk_send',id=self.cs,message='Name them'); h=self.take(self.k); C='c'*12
  self.call('talk_report',self.k['auth'],handoff_id=h['id'],agent='claude',mark=C,copy=True); self.answer(h,'a',pc=self.k); g=self.call('talk_get',id=s['id']); self.assertEqual((g['session'],g['copied']),(ts.ts_id(self.k['pc'],C),True))
  rows=self.rows(self.k,[row(),row(C)]); self.assertEqual([r['id'] for r in rows],[self.cs],'the one on the screen stays by itself')
  self.call('talk_report',self.k['auth'],_code=400,handoff_id=h['id'],mark='zz')
 def test_what_takes_no_reply_says_why(self):
  self.rows(self.k,[row(),row(B,'codex')]); b=ts.ts_id(self.k['pc'],B); g=self.open(self.k,b,said(turn('Count','12'),agent='codex')); self.assertIn('no known safe way',g['cannot']); self.assertTrue(g['read']); self.assertIn('no known safe way',self.call('talk_send',id=b,message='x')['cannot'])
  n=self.call('talk_send',id=b,message='Go on here',fresh=True,to=self.pc['pc'],agent='claude'); self.assertEqual((n['how'],n['quoted']),('fresh',1)); h=self.take(); self.assertIn('12',h['prompt']); self.assertTrue(h['prompt'].endswith('Go on here')); self.assertNotIn('session',h['talk'])
  g=self.open(self.k,self.cs,said(turn('a','b'),state='busy')); self.assertEqual((g['busy'],g['cannot']),(True,'')); self.assertIn('at work in this conversation',self.call('talk_send',_code=400,id=self.cs,message='x')['error'])
  g=self.open(self.k,self.cs,dict(gone=True)); self.assertIn('no longer on',g['cannot'])
  self.report(); forget(); g=self.call('session_get',id=self.cs); self.assertIn('aihub.py talks on',g['cannot']); self.assertEqual((g['read'],g['report']['text'],g['report']['task']),(False,'Three makers matter.','Look into routers')); self.assertEqual([r['title'] for r in self.call('session_list')['rows']],['Look into routers'])
  self.assertEqual([p['state'] for p in self.call('session_list')['places'] if p['name']=='lab-'+self.t],['not_on'])
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps(dict(client='aihub-1.92.0',hostname='lab')),self.k['id']))
  self.assertIn('takes aihub-1.107.0 or newer',self.call('session_get',id=self.cs)['cannot'])
  for bad in ('cs_x','tk_'+'0'*16,'cs_pc-000000000000_'+A,'',None,5): self.assertIn('error',self.call('session_get',_code=400,id=bad))
 def test_a_connected_app(self):
  k='oc_'+self.t
  with store.connect() as c: c.execute("INSERT INTO tokens(id,label,hash,created) VALUES(?,?,?,?)",(k,'Connector: App '+self.t,'h'+self.t,time.time()))
  self.addCleanup(lambda: store.tokens_revoke(k)); store.agent_status_report(k,'claude-duet','stopped',session='chat-1',task='Plan the week',result='Planned.'); [r]=self.call('session_list')['rows']; self.assertEqual((r['title'],r['text']),('Plan the week','Planned.'))
  p=store.create_project('App '+self.t)['id']; self._save(p,{'plan.md':'one'},k,session='chat-1')
  g=self.call('session_get',id=r['id']); self.assertIn('takes no messages from the hub',g['cannot']); self.assertEqual([(s['revision'],[f['path'] for f in s['files']]) for s in g['report']['saves']],[(1,['plan.md'])])
 def _save(self,p,files,key,summary='',session='',remove=()):
  """A save by this key, as any way of saving makes one. Returns its revision."""
  from hubstore.blobs import put_blob
  from hubstore.holders import holder as make
  from hubstore.lookups import _manifest
  from hubstore.revisions import _commit
  import hashlib
  for t in files.values(): put_blob(hashlib.sha256(t.encode()).hexdigest(),t.encode())
  with store.connect() as c:
   c.execute('BEGIN IMMEDIATE'); rev=c.execute('SELECT revision FROM projects WHERE id=?',(p,)).fetchone()[0]; man={k:v for k,v in (_manifest(c,p,rev) if rev else {}).items() if k not in remove}; man.update({k:hashlib.sha256(t.encode()).hexdigest() for k,t in files.items()})
   _commit(c,p,rev+1,dict(summary=summary,event_id='e'+tag()),man,key,holder=make(key,session=session,c=c)); c.execute('UPDATE projects SET revision=? WHERE id=?',(rev+1,p)); return rev+1
 def test_the_files_are_those_that_were_really_saved(self):
  p=store.create_project('Files '+self.t)['id']; q=store.create_project('Other '+self.t)['id']; self._save(p,{'a.md':'1','old.md':'x'},self.pc['id'])
  long='I compared the three makers and wrote down what each of them says.'
  r2=self._save(p,{'a.md':'2','b.md':'1'},self.k['id'],remove=('old.md',)); r3=self._save(p,{'c.md':'1'},self.k['id'],summary=long); r4=self._save(p,{'d.md':'1'},self.k['id']); r5=self._save(p,{'e.md':'1'},self.pc['id']); r6=self._save(q,{'z.md':'1'},self.k['id'])
  self.assertEqual(self.call('talk_save',self.k['auth'],project_id=p,revision=r2,mark=A),{'saved':True}); self.assertIn('not a save this computer',self.call('talk_save',self.k['auth'],_code=400,project_id=p,revision=r5,mark=A)['error']); self.call('talk_save',self.k['auth'],project_id=p,revision=r4,mark=B)
  self.rows(self.k,[row(project=p)]); g=self.open(self.k,self.cs,said(turn('Compare',long,30,end=time.time()-1,saves=[[q,r6],[p,99]]),project=p)); [t]=g['turns']
  self.assertEqual([(s['project'],s['revision']) for s in t['saves']],[(p,r2),(p,r3),(q,r6)],'said at the save, named by its answer, printed by its tools; never a revision that is not there'); self.assertEqual(t['unsure'],[],'the one of another conversation, and of another computer, are neither')
  f={x['path']:x for x in t['saves'][0]['files']}; self.assertEqual({k:v['op'] for k,v in f.items()},{'a.md':'change','b.md':'add','old.md':'delete'}); self.assertEqual((f['a.md']['revision'],f['old.md']['revision']),(r2,1)); self.assertTrue(f['old.md']['hash']); self.assertEqual(g['project_name'],'Files '+self.t)
  r7=self._save(p,{'f.md':'1'},self.k['id'],summary='Something else altogether, by hand'); g=self.open(self.k,self.cs,said(turn('Compare',long,30,end=time.time()-1),project=p)); self.assertEqual([s['revision'] for s in g['turns'][0]['unsure']],[r7])
 def test_the_files_of_a_message_of_talk(self):
  p=store.create_project('Quick '+self.t)['id']; s=self.call('talk_send',message='Write it',to=self.k['pc'],agent='claude'); h=self.take(self.k); r=self._save(p,{'w.md':'1'},self.k['id'])
  with store.connect() as c: c.execute('UPDATE checkpoints SET metadata=? WHERE project=? AND revision=?',(json.dumps(dict(summary='',event_id=f"worker-{h['id']}/1")),p,r))
  self.answer(h,'Done',pc=self.k); [t]=self.call('talk_get',id=s['id'])['turns']; self.assertEqual([(x['revision'],x['files'][0]['path']) for x in t['saves']],[(r,'w.md')])
 def test_close_and_open_again(self):
  self.rows(self.k,[row(messages=3)]); self.assertEqual(self.call('session_close',id=self.cs),dict(id=self.cs,closed=True)); self.assertEqual(self.call('session_list')['rows'],[]); [r]=self.call('session_list',closed=True)['rows']; self.assertTrue(r['closed'])
  self.assertEqual([r['closed'] for r in self.call('session_list',q='routers')['rows']],[True],'a closed one is still found'); self.assertEqual(len(self.rows(self.k,[row(messages=3,at=round(time.time()))])),0,'its agent went on by itself: it stays closed')
  self.assertEqual(len(self.rows(self.k,[row(messages=4)])),1,'you wrote in it again'); self.call('session_close',id=self.cs); self.call('session_close',id=self.cs,closed=False); self.assertEqual(len(self.call('session_list')['rows']),1)
  self.open(self.k,self.cs,said(turn('Which makers?','Three.'))); s=self.call('talk_send',id=self.cs,message='Name them'); self.answer(self.take(self.k),'a',pc=self.k); self.call('talk_set',id=s['id'],archived=True); self.assertEqual(self.call('talks_list')['rows'],[]); self.assertEqual(len(self.call('talks_list',archived=None)['rows']),1)
  self.rows(self.k,[row(messages=9)]); self.assertEqual([r['id'] for r in self.call('talks_list')['rows']],[s['id']],'going on in it at the computer opens it here too')
 def test_a_script_with_the_web_token_reads_none(self):
  with unittest.mock.patch('hubweb.portal_login.required',return_value=True):
   for op,a in (('session_list',{}),('session_get',dict(id=self.cs)),('talk_send',dict(id=self.cs,message='x'))):
    r=self.http.post('/api/rpc',json=dict(op=op,args=dict(a,_by_hand=True)),headers=self.web); self.assertEqual(r.status_code,403,r.text)
  for op in ('session_list','session_get','session_close'): self.assertEqual(self.http.post('/api/rpc',json=dict(op=op,args=dict(id=self.cs) if op!='session_list' else {}),headers=self.k['auth']).status_code,400,op)
 def test_a_computer_that_does_not_answer(self):
  self.call('session_list'); [j]=tl.JOBS.values(); j['made']-=tl.TL_LATE+1; g=self.call('session_list'); self.assertIn('did not answer in time',' '.join(g['notes'])); self.assertFalse(tl.settle(self.k['id'],'nope',{}))

from hub_tests.admins_cases import AdminBase   # noqa: E402
class TalkSessionsPeopleTests(_Line,AdminBase):
 def call(self,op,_auth=None,_code=200,**args):
  r=self.http.post('/api/rpc',json={'op':op,'args':args},headers=_auth or self.web); self.assertEqual(r.status_code,_code,(op,r.text)); return r.json()
 def setUp(self): super().setUp(); _clear(); _wipe(); forget(); self.t=tag(); [self.addCleanup(f) for f in (_clear,_wipe,forget)]
 def ok(self,r): self.assertEqual(r.status_code,200,r.text); return r.json()
 def test_everybody_has_their_own(self):
  sam=self.session('ts-'+self.t); s=self.person('ts-'+self.t); mia=self.session('tm-'+self.t); m=self.person('tm-'+self.t); own,_=self.make_admin('to-'+self.t,'owner')
  sp,mp,hub=[_computer(n+self.t,client='aihub-1.107.0',user=u) for n,u in (('sam-',s),('mia-',m),('hub-',''))]
  for k in (sp,mp,hub): self.addCleanup(store.tokens_revoke,k['id']); self.wait(k)
  self.ok(self.me(sam,'me_session_list')); self.assertEqual([self.wait(k) for k in (mp,hub)],[[],[]],'only their own computers are asked'); p=store.create_project('Closed '+self.t)['id']; self.serve(sp,[row(project=p)])
  [r]=self.ok(self.me(sam,'me_session_list'))['rows']; self.assertEqual((r['computer'],r['project'],r['project_name']),('sam-'+self.t,'',''),'a project they are no member of is not named'); id=r['id']
  self.ok(self.me(sam,'me_session_get',id=id)); self.serve(sp,talk=said(turn('Mine','yes'))); self.assertEqual(self.ok(self.me(sam,'me_session_get',id=id))['turns'][0]['said'],'Mine')
  for tok,op in ((mia,'me_session_get'),(mia,'me_session_close'),(own,'session_get'),(own,'session_close')): self.assertEqual(self.me(tok,op,id=id).status_code,400,op)
  self.assertRaises(ValueError,session_ops.session_get,id,_by_hand=True); self.assertEqual(session_ops.session_list(_by_hand=True)['rows'],[],'nor the hub\'s own account'); self.assertEqual(self.me(mia,'me_talk_send',id=id,message='x').status_code,400); self.assertEqual(self.ok(self.me(mia,'me_session_list'))['rows'],[])
  got=self.ok(self.me(sam,'me_talk_send',id=id,message='And?')); self.assertEqual(got['how'],'session'); [w]=store.prompt_handoffs_poll(sp['id'])['waiting']; self.assertTrue(w['go_on']); self.assertEqual(self.ok(self.me(sam,'me_talk_get',id=got['id']))['session'],id)
  store.key_policy(self.ps(s),True,False); self.assertEqual(self.me(sam,'me_talk_send',id=id,message='no').status_code,403); self.assertTrue(self.ok(self.me(sam,'me_session_close',id=id))['closed'])
  aud,_=self.make_admin('au-'+self.t,'auditor'); self.assertEqual(self.me(aud,'session_list').status_code,403)

class TalkSessionsPageTests(unittest.TestCase):
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_page(self):
  r=subprocess.run(['node',str(ROOT/'portal_tests'/'talk_sessions_test.js')],capture_output=True,text=True,timeout=240); self.assertEqual(r.returncode,0,r.stderr+r.stdout)

from hub_tests.agent_asks_cases import AgentAskRealClaudeTests as _Real   # noqa: E402
@unittest.skipIf(sys.platform=='win32' or not shutil.which('claude') or os.environ.get('AIHUB_SKIP_REAL_CLAUDE'),'the real claude is not installed here')
class TalkSessionsRealClaudeTests(_Base):
 """This hub over HTTP, the real client (its hooks, its waiting call, a push and a quick task) and the real Claude Code in a terminal with a stand-in for its API."""
 place=_Real.place; client=_Real.client; stand_in=_Real.stand_in
 def test_from_a_terminal_to_talk_and_back(self):
  forget(); self.addCleanup(forget); _wipe(); self.addCleanup(_wipe); rc=self.place(); proj=self.proj; main=self.main
  SAYS=('which makers matter','write it down','and from the hub?','slow work now','go on in the same one','once more')
  def script(d):
   last=d['messages'][-1]; s='\n'.join(rc.said(m) for m in d['messages'] if m['role']=='user'); s=s[max(s.rfind(w) for w in SAYS):]
   if rc.results(last): return [dict(type='text',text='I wrote the three makers into notes.md and saved it to the hub.')]
   if 'write it down' in s: return [dict(type='text',text='First the file.'),dict(type='tool_use',id='toolu_%d'%time.time_ns(),name='Bash',input=dict(command=f'echo makers > notes.md; {sys.executable} {main} push',description='x'))]
   if 'slow' in s: time.sleep(6)
   return [dict(type='text',text='Answer to: '+next((w for w in SAYS if w in s),'?'))]
  api,env=self.stand_in(rc,script); f=self.home/'.claude'/'settings.json'; s=json.loads(f.read_text()); s['permissions']=dict(allow=['Bash'],defaultMode='default'); f.write_text(json.dumps(s))
  a=self.conf/'agent.json'; a.write_text(json.dumps(dict(json.loads(a.read_text()) if a.exists() else dict(projects={}),talks=True)))   # what `aihub.py talks on` writes for a person at a terminal
  with store.connect() as c: c.execute('UPDATE tokens SET info=? WHERE id=?',(json.dumps(dict(client='aihub-1.107.0',hostname='laptop')),self.key['id']))   # as its receiver says it
  line=subprocess.Popen([sys.executable,'-c',f"import sys; sys.path.insert(0,{str(main.parent)!r}); import aihub; from pathlib import Path; from aihubclient import talk_find; aihub.CONFIG=Path({str(self.conf/'config.json')!r}); aihub.AGENT_CONFIG=aihub.CONFIG.with_name('agent.json'); talk_find.tick(aihub); sys.stdin.read()"],env=env,cwd=str(proj),stdin=subprocess.PIPE); self.addCleanup(lambda: (line.kill(),line.wait(20),line.stdin.close()))
  def until(what,f,seconds=30):
   end=time.time()+seconds
   while time.time()<end:
    got=f()
    if got: return got
    time.sleep(0.2)
   self.fail(what+'\n'+t.text()[-700:]+repr(self.call('session_list'))[:1500])
  t=rc.Terminal(['claude'],str(proj),env); self.addCleanup(t.end); until('claude did not start',lambda: 'for shortcuts' in t.text() or 'accept edits' in t.text() or 'manual' in t.text(),40); time.sleep(1)
  t.prompt('which makers matter'); row=until('it is not listed',lambda: next((r for r in self.call('session_list')['rows'] if r['messages'] and 'which makers' in r['text']),None)); self.assertEqual((row['agent'],row['project']),('claude',self.pid)); id=row['id']
  def read(ok):
   def look():
    g=self.call('session_get',id=id); return g if g['read'] and ok(g) else None
   return look
  time.sleep(1); t.prompt('write it down'); g=until('the save does not show',read(lambda g: len(g['turns'])>1 and g['turns'][1]['saves'])); self.assertEqual(g['turns'][1]['answer'],'I wrote the three makers into notes.md and saved it to the hub.'); self.assertEqual(g['turns'][1]['steps'],['First the file.'])
  s=g['turns'][1]['saves'][0]; self.assertEqual((s['project'],[(x['path'],x['op']) for x in s['files'] if x['path']=='notes.md']),(self.pid,[('notes.md','add')])); self.assertEqual(g['turns'][0]['saves'],[]); g=until('it is not seen as open',read(lambda g: g['state']=='open'))
  sid=next(p.stem for p in (self.home/'.claude'/'projects').glob('*/*.jsonl')); self.assertNotIn(sid,json.dumps(g),'the agent\'s own id for it stays on the computer')
  got=self.call('talk_send',id=id,message='and from the hub?'); self.client(env,'task','run','--id',got['handoff']); [x]=self.call('talk_get',id=got['id'])['turns']; self.assertEqual(x['status'],'answered',x); self.assertIn('Answer to: and from the hub?',x['reply']); self.assertIn('went on in a copy',x['reply'])
  k=self.call('talk_get',id=got['id']); self.assertTrue(k['copied']); self.assertNotEqual(k['session'],id); self.assertNotIn('from the hub?',next((self.home/'.claude'/'projects').glob(f'*/{sid}.jsonl')).read_text(),'the one on the screen is as it was')
  t.prompt('slow work now'); until('it is not seen at work',read(lambda g: g['busy'])); self.assertIn('at work in this conversation',self.call('talk_send',_code=400,id=id,message='x')['error']); until('it did not finish',read(lambda g: g['state']=='open')); t.end()
  until('it is not seen as closed',read(lambda g: g['state']=='closed')); got=self.call('talk_send',id=id,message='go on in the same one'); self.client(env,'task','run','--id',got['handoff']); [x]=self.call('talk_get',id=got['id'])['turns']; self.assertEqual((x['status'],x['reply'].strip()),('answered','Answer to: go on in the same one')); k=self.call('talk_get',id=got['id']); self.assertEqual((k['session'],k['copied']),(id,False))
  g=until('the reply is not in the conversation itself',read(lambda g: any('go on in the same one' in y['said'] for y in g['turns']))); self.assertEqual(len(g['turns']),4); self.call('talk_send',id=got['id'],message='once more'); h=self.call('talk_get',id=got['id'])['turns'][-1]; self.client(env,'task','run','--id',h['handoff']); self.assertIn('once more',self.call('talk_get',id=got['id'])['turns'][-1]['reply'])
