"""Why is this line here (hub 1.293.0; hubstore/file_lines.py, docs/who-wrote-this.md): the walk against what really happened on random edits, line
endings, a file made again, pruned versions, what is refused, who may ask, and the pages' own tests."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import random, shutil as _shutil, subprocess as _subprocess
import store
from hubstore import file_lines as fl
from hub_tests.teamwork_users_cases import UsersBase
__all__=['FileLinesTests','FileLinesAccessTests','FileLinesLiveTests','FileLinesPageTests']

def _per_line(got):
 out=[]
 for a,n,r in got['runs']:
  assert a==len(out)+1; out+=[r]*n
 return out
class FileLinesTests(unittest.TestCase):
 def setUp(self): self.t=tag(); self.p=store.create_project('Lines '+self.t)['id']
 def put(self,text,path='a.txt',**kw):
  rev=store.get_project(self.p,history=False)['revision']
  return store.patch_files(self.p,rev,kw.pop('summary','s'),[dict(path=path,content=text) if text is not None else dict(path=path,delete=True)],**kw)['revision']
 def test_random_edits_with_lines_that_are_all_different(self):
  """Every line's text is made once, so the revision that made it is known for sure."""
  for seed in range(6):
   rnd=random.Random(seed); n=[0]; born={}
   def new(rev):
    n[0]+=1; t=f'line {n[0]}'+' '*rnd.randrange(2); born[t]=rev; return t
   lines=[new(1) for _ in range(rnd.randrange(1,40))]; versions=[(1,list(lines))]
   for rev in range(2,rnd.randrange(5,60)):
    for _ in range(rnd.randrange(1,5)):
     at=rnd.randrange(len(lines)+1); what=rnd.random()
     if what<.45: lines[at:at]=[new(rev) for _ in range(rnd.randrange(1,4))]
     elif what<.75: lines[at:at+rnd.randrange(1,4)]=[]
     elif at<len(lines): lines[at]=new(rev)
    versions.append((rev,list(lines)))
   for upto in (len(versions),max(1,len(versions)//2)):
    v=versions[:upto]; got,last=fl.fl_blame(v[-1][1],((r,l,r==1) for r,l in reversed(v)))
    self.assertEqual(got,[born[x] for x in v[-1][1]]); self.assertGreaterEqual(last,1)
 def test_random_edits_with_repeated_lines(self):
  """Lines that repeat may be matched more than one way: whoever is named, the line stands in every version since then, and a line that is named for a
  version is one that the version put in."""
  for seed in range(8):
   rnd=random.Random(100+seed); lines=[rnd.choice('abc') for _ in range(20)]; v=[(1,list(lines))]
   for rev in range(2,25):
    at=rnd.randrange(len(lines)+1); lines[at:at+rnd.randrange(3)]=[rnd.choice('abcd') for _ in range(rnd.randrange(3))]; v.append((rev,list(lines)))
   got,_=fl.fl_blame(v[-1][1],((r,l,r==1) for r,l in reversed(v))); texts=dict(v); self.assertNotIn(None,got)
   for line,rev in zip(v[-1][1],got):
    for r in range(rev,25): self.assertIn(line,texts[r])
   for rev in set(got):   # no more lines are named for a version than its change put in
    from hubstore.textpatch import line_opcodes
    if rev>1: self.assertLessEqual(got.count(rev),sum(j2-j1 for tag_,_,_,j1,j2 in line_opcodes(texts[rev-1],texts[rev]) if tag_!='equal'))
 def test_through_the_store(self):
  self.put('one\ntwo\nthree\n',summary='Start',prompt='Write three lines'); self.put('x\n','other.txt'); r3=self.put('one\ntwo!\nthree\n',summary='Louder',model='m-1'); r4=self.put('zero\none\ntwo!\nthree\n')
  store.revision_name_set(self.p,r3,'The loud one'); got=store.file_lines(self.p,'a.txt')
  self.assertEqual(got['runs'],[[1,1,r4],[2,1,1],[3,1,r3],[4,1,1]]); self.assertEqual(sorted(got['revisions']),['1',str(r3),str(r4)])
  one,three=got['revisions']['1'],got['revisions'][str(r3)]
  self.assertEqual((one['summary'],one['prompt'],one.get('before')),('Start','Write three lines',None)); self.assertTrue(one['added']); self.assertEqual((three['before'],three['name'],three['model']),(r3-1,'The loud one','m-1')); self.assertEqual(got['revisions'][str(r4)]['before'],r3)
  self.assertEqual(store.file_lines(self.p,'a.txt',r3)['runs'],[[1,1,1],[2,1,r3],[3,1,1]]); self.assertIsNone(got['before']); self.assertTrue(got['complete'])
 def test_line_endings_and_spaces(self):
  self.put('a\nb\nc'); r2=self.put('a\r\nb\r\nc\r\n'); self.assertEqual(_per_line(store.file_lines(self.p,'a.txt')),[1,1,1])   # only how the lines end changed
  r3=self.put('a\r\nb \r\nc\r\n'); self.assertEqual(_per_line(store.file_lines(self.p,'a.txt')),[1,r3,1]); self.assertEqual(r3,r2+1)
  self.put('',path='e.txt'); self.assertEqual(store.file_lines(self.p,'e.txt')['runs'],[]); self.assertEqual(fl.fl_lines('\n\na'),['','','a'])
 def test_deleted_and_made_again(self):
  self.put('a\nb\n'); self.put(None); r3=self.put('a\nb\n'); r4=self.put('a\nb\nc\n'); self.assertEqual(_per_line(store.file_lines(self.p,'a.txt')),[r3,r3,r4])
 def test_pruned_versions(self):
  revs=[self.put('\n'.join(f'l{i}' for i in range(n))+'\n',summary=f'Up to {n}') for n in range(1,8)]
  store.checkpoints_prune(self.p,3); store.gc_blobs(); got=store.file_lines(self.p,'a.txt'); per=_per_line(got)
  self.assertEqual(per[-2:],revs[-2:]); self.assertEqual(got['revision'],revs[-1])
  named={int(k):v for k,v in got['revisions'].items()}
  for i,r in enumerate(per):
   if r is None: self.assertLessEqual(i+1,got['before'])   # stood there already in that revision
   else: self.assertIn(i+1,[r,*named[r].get('between',[])])
 def test_a_missing_text_in_between_is_said(self):
  a,b,c_=self.put('a\n'),self.put('a\nb\n'),self.put('a\nb\nc\n')
  with store.connect() as c: h=c.execute('SELECT hash FROM file_versions WHERE project=? AND path=? AND revision=?',(self.p,'a.txt',b)).fetchone()[0]; keep=bytes(c.execute('SELECT data FROM blobs WHERE hash=?',(h,)).fetchone()[0]); c.execute('DELETE FROM blobs WHERE hash=?',(h,))
  try: got=store.file_lines(self.p,'a.txt')
  finally:
   with store.connect() as c: c.execute('INSERT INTO blobs(hash,data) VALUES(?,?)',(h,keep))
  self.assertEqual(_per_line(got),[a,c_,c_]); self.assertEqual(got['revisions'][str(c_)]['between'],[b])
 def test_budget_says_how_far_it_got(self):
  for n in range(1,7): self.put('\n'.join(f'l{i}' for i in range(n))+'\n')
  with unittest.mock.patch.object(fl,'FL_VERSIONS',3): got=store.file_lines(self.p,'a.txt')
  self.assertEqual(_per_line(got),[None]*4+[5,6]); self.assertEqual((got['before'],got['versions']),(4,3))
  tick=iter(range(0,10_000,10)); owner,last=fl.fl_blame(['a','b'],iter([(9,['a','b'],False),(8,['a'],True)]),5,lambda: next(tick)); self.assertEqual((owner,last),([None,None],9))
 def test_refused_in_plain_words(self):
  self.put('x\0y',path='z.txt')
  save(self.p,{'b.bin':bytes(range(256))})
  for path,why in (('nope.txt','File not found'),('z.txt','not a text file'),('b.bin','not a text file')):
   with self.assertRaisesRegex(ValueError,why): store.file_lines(self.p,path)
  self.put('a\n'*20)
  with unittest.mock.patch.object(fl,'FL_FILE_MAX',10), self.assertRaisesRegex(ValueError,'too large'): store.file_lines(self.p,'a.txt')
  with unittest.mock.patch.object(fl,'FL_LINES_MAX',10), self.assertRaisesRegex(ValueError,'too many'): store.file_lines(self.p,'a.txt')
  for bad in (True,'2',1.5):
   with self.assertRaises(ValueError): store.file_lines(self.p,'a.txt',bad)
 def test_task_and_secret(self):
  self.put('a\n'); h='h_'+self.t; now=time.time(); r=self.put('a\nb\n',event_id='task-'+h,prompt='Use sk-ant-api03-'+'a'*90+' please')
  with store.connect() as c: c.execute("INSERT INTO board_tasks(id,project,title,status,handoff,created,updated) VALUES(?,?,?,'done',?,?,?)",('t_'+self.t,self.p,'Add b',h,now,now))
  self.addCleanup(self._drop,'t_'+self.t); got=store.file_lines(self.p,'a.txt')['revisions'][str(r)]
  self.assertEqual(got['task'],dict(id='t_'+self.t,title='Add b')); self.assertNotIn('a'*60,got['prompt'])
 def _drop(self,id):
  with store.connect() as c: c.execute('DELETE FROM board_tasks WHERE id=?',(id,))
 def test_line_history_is_short(self):
  self.put('\n'.join(f'l{i}' for i in range(100))+'\n',summary='Made',prompt='p'*900); r=self.put('\n'.join('new' if i==49 else f'l{i}' for i in range(100))+'\n',summary='One line')
  got=store.line_history(self.p,'a.txt',45,10); self.assertEqual(got['lines'],['45-49: r1',f'50-50: r{r}','51-54: r1']); self.assertEqual(set(got['revisions']),{'r1',f'r{r}'})
  self.assertEqual(len(got['revisions']['r1']['prompt']),300); self.assertNotIn('task',got['revisions']['r1']); self.assertEqual(got['revisions'][f'r{r}']['before'],1); self.assertEqual(got['total_lines'],100)
  self.assertEqual(store.line_history(self.p,'a.txt',99,400)['lines'],['99-100: r1'])
  for kw in (dict(start_line=0),dict(line_count=401),dict(start_line=101),dict(start_line=True)):
   with self.assertRaises(ValueError): store.line_history(self.p,'a.txt',**kw)
 def test_a_long_file_with_many_versions_is_quick(self):
  rnd=random.Random(5); lines=[f'    value_{i} = {i*7}' if i%5 else '' for i in range(5000)]; v=[]
  for rev in range(1,201):
   for _ in range(3): lines[rnd.randrange(len(lines))]=f'changed in {rev} {rnd.random()}'
   v.append((rev,list(lines)))
  t0=time.monotonic(); owner,_=fl.fl_blame(v[-1][1],((r,l,r==1) for r,l in reversed(v))); took=time.monotonic()-t0
  self.assertNotIn(None,owner); self.assertLess(took,20); print(f'  who wrote each of 5,000 lines, 200 versions: {took:.2f} s')

class FileLinesAccessTests(UsersBase):
 def test_as_reading_the_file(self):
  from hubstore import access
  from hubweb import operations
  for op in ('file_lines','line_history'):
   self.assertIn(op,operations.OPS); access.authorize(self.v,op,{'project_id':self.p,'path':'a.txt'})   # a viewer reads it
   with self.assertRaises(PermissionError): access.authorize(self.s,op,{'project_id':self.q,'path':'q.txt'})   # not their project
  got=store.file_lines(self.p,'a.txt'); self.assertTrue(got['runs'])
 def test_over_the_wire(self):
  from starlette.testclient import TestClient
  from hubweb import login_creds as lc
  import server
  http=TestClient(server.app,raise_server_exceptions=False); web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':lc.ORIGIN}
  ask=lambda h,p,path: http.post('/api/rpc',json=dict(op='file_lines',args=dict(project_id=p,path=path)),headers=h)
  key=lambda who: {'Authorization':'Bearer '+self.keys[who]['token']}
  r=ask(web,self.p,'a.txt'); self.assertEqual(r.status_code,200,r.text); self.assertTrue(r.json()['runs'])
  self.assertEqual(ask(key('vic'),self.p,'a.txt').status_code,200); self.assertEqual(ask(key('sam'),self.q,'q.txt').status_code,403)

class FileLinesLiveTests(unittest.TestCase):
 """The page's part against a real hub on 127.0.0.1 (portal_tests/who_wrote_live.js): who wrote what, a box ticked over somebody else's save, Undo."""
 @unittest.skipUnless(_shutil.which('node'),'node is not installed')
 def test_the_page_and_the_hub(self):
  from hub_tests.agent_asks_cases import hub_here
  import server
  t=tag(); p=store.create_project('Live lines '+t)['id']; save(p,{'n.md':'# To do\n\n- [ ] Milk\n- [ ] Bread\n'},'A list',prompt='Make a list'); save(p,{'n.md':'# To do\n\n- [ ] Milk\n- [ ] Bread\n- [ ] Tea\n'},'Tea too')
  async def app(scope,receive,send): await server.app(scope,receive,send)
  url=hub_here(self,app); r=_subprocess.run(['node',str(ROOT/'portal_tests'/'who_wrote_live.js'),url,p],capture_output=True,text=True,timeout=120); self.assertEqual(r.returncode,0,r.stdout+r.stderr)
  got=store.get_project(p); said=[h['metadata']['summary'] for h in got['history']][::-1]; self.assertEqual(said,['A list','Tea too','Ticked in the portal: Milk, Tea','Somebody else','Ticked in the portal: Bread','Undo: Ticked in the portal: Bread'])
  self.assertEqual(store.read_file(p,'n.md',include_base64=False)['text'],'# To do now\n\n- [x] Milk\n- [ ] Bread\n- [x] Tea\n')

@unittest.skipUnless(_shutil.which('node'),'node is not installed')
class FileLinesPageTests(unittest.TestCase):
 """Who wrote this, Ask for a change and the boxes in Markdown on a stand-in page (portal_tests/who_wrote_test.js)."""
 def test_page(self):
  r=_subprocess.run(['node',str(ROOT/'portal_tests'/'who_wrote_test.js')],capture_output=True,text=True,timeout=120)
  self.assertEqual(r.returncode,0,r.stdout+r.stderr)
