"""Take one task's work back out (hub 1.271.0; hubstore/take_out.py, hubweb/take_out_ops.py, docs/take-work-back-out.md): the merge of one text, whose saves are a
task's, files that came, went, moved and were renamed, later work on the same lines and the three ways on, the proposed change it makes, and back again."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, random, secrets, shutil, subprocess, time
import store
from hubstore import take_out as to
from hub_tests.admins_cases import AdminBase
from hub_tests.cost_stops_cases import _x
from hub_tests.board_cases import _t
from hubweb import operations
__all__=['TakeOutTextTests','TakeOutTests','TakeOutClashTests','TakeOutFileTests','TakeOutTaskTests','TakeOutRightsTests','TakeOutLiveTests','TakeOutPageTests']
ROOT=Path(__file__).resolve().parents[1]
def U(a,n,b): return to.undo_text(a,n,b)

def _people_gone(test):
 """The people that this test signs in go again: a hub holds 500, and the whole suite shares one."""
 def people():
  with store.connect() as c: return {r['id'] for r in c.execute('SELECT id FROM users').fetchall()}
 had=people()
 def gone():
  for u in people()-had:
   for k in _x('SELECT token FROM token_users WHERE user=?',u): _x('DELETE FROM tokens WHERE id=?',k['token'])
   for t,col in (('token_users','user'),('sso_identities','user'),('sso_sessions','user'),('sso_members','user'),('users','id')): _x(f'DELETE FROM {t} WHERE {col}=?',u)
 test.addCleanup(gone)

class TakeOutTextTests(unittest.TestCase):
 def clean(self,after,now,before,want):
  got=U(after,now,before); self.assertEqual((got['text'],got['clashes'],got['astray']),(want,[],False))
 def test_what_came_later_in_other_places_stays(self):
  self.clean('a\nNEW\nb\nc\n','a\nNEW\nb\nc\nlater\n','a\nb\nc\n','a\nb\nc\nlater\n'); self.clean('a\nB2\nc\n','A2\nB2\nc\n','a\nb\nc\n','A2\nb\nc\n')
  self.clean('a\nNEW\nb\n','a\nNEW\nmine\nb\n','a\nb\n','a\nmine\nb\n')   # right under what it added
  self.clean('a\nc\n','x\na\nc\n','a\nb\nc\n','x\na\nb\nc\n')            # it had taken a line away
 def test_lines_that_were_moved_go_from_where_they_stand_now(self):
  block='def pay():\n    charge()\n    return True\n'; mid=''.join(f'middle {i}\n' for i in range(5)); after='top\n'+block+mid+'end\n'
  got=U(after,'top\n'+mid+block+'end\nmore\n','top\n'+mid+'end\n'); self.assertEqual((got['text'],got['clashes'],got['moved']),('top\n'+mid+'end\nmore\n',[],1))
  got=U('one\nprice = net * 1.19\ntwo\nthree\n','one\ntwo\nthree\nprice = net * 1.19\n','one\nprice = net\ntwo\nthree\n'); self.assertEqual((got['text'],got['moved']),('one\ntwo\nthree\nprice = net\n',1))
  got=U(after,'top\n'+mid+'end\ndef pay():\n    charge()\n    log()\n    return True\n','top\n'+mid+'end\n'); self.assertTrue(got['astray'],'moved and changed: the hub cannot say what is left of it')
  self.assertFalse(U(after,'top\n'+mid+'end\nx\n','top\n'+mid+'end\n')['astray'],'somebody took it out by hand')
 def test_the_same_lines_changed_later_are_a_clash_with_both_texts(self):
  got=U('a\nprice 2\nc\n','a\nprice 3\nc\nz\n','a\nprice 1\nc\n'); self.assertEqual(got['clashes'],[dict(lines=[2,2],now='price 3\n',before='price 1\n',task='price 2\n')]); self.assertEqual(got['text'],'a\nprice 1\nc\nz\n')
  got=U('a\nn1\nn2\nn3\nb\n','a\nn1\nn2 changed\nn3\nb\n','a\nb\n'); self.assertEqual((len(got['clashes']),got['clashes'][0]['before']),(1,''))
 def test_line_endings_and_the_last_line(self):
  self.clean('a\r\nNEW\r\nb\r\n','a\r\nNEW\r\nb\r\nz\r\n','a\r\nb\r\n','a\r\nb\r\nz\r\n')
  self.clean('a\nb\n','a\nb\nz\n','a\r\nb\r\n','a\r\nb\r\nz\r\n')            # it had changed the endings of the whole file
  self.clean('a\nb\nc\n','X\na\nb\nc\n','a\nb','X\na\nb')                    # and here it had given the last line a break
  self.clean('a\nb','X\na\nb','a\nb\n','X\na\nb\n'); self.clean('a\nb\nc','a\nb\nc\nz','a\nb','a\nb\nz')
 def test_a_form_feed_is_no_line_break(self):
  """Neither here nor on the clash screen, in a merged save or in a diff: none of them may add a line break behind one."""
  from hubstore.textpatch import apply_diff, merge3, merge_regions
  sep=chr(0x2028); base=f'a\n\x0cclass X\nb {sep} c\nd\n'; ours,theirs=base.replace('d\n','D\n'),base.replace('a\n','A\n'); want=f'A\n\x0cclass X\nb {sep} c\nD\n'
  self.assertEqual(merge_regions(base,ours,theirs),[{'same':want}]); self.assertEqual(merge3(base,ours,theirs),(want,[])); self.assertEqual(apply_diff(base,'@@ -4 +4 @@\n-d\n+D\n')[0],ours); self.clean(ours,want,base,theirs)
 def test_a_file_with_both_line_endings_keeps_them(self):
  self.clean('a\r\nb\nc\r\nd\nNEW\nx\r\n','a\r\nb\nc\r\nd\nNEW\nx\r\nlater\n','a\r\nb\nc\r\nd\nx\r\n','a\r\nb\nc\r\nd\nx\r\nlater\n')
  self.clean('a\nb\nNEW\r\n','a\nb\nNEW\nc\n','a\nb\n','a\nb\nc\n'); self.clean('a\r\nb\nNEW\r\nc\n','a\nb\nNEW\nc\nd\n','a\r\nb\nc\n','a\nb\nc\nd\n')   # somebody made them all the same since
 def test_random_changes_in_separate_places(self):
  """Take A out of A then B: the same as B alone."""
  rnd=random.Random(71)
  for k in range(600):
   nl=rnd.choice(('\n','\n','\r\n')); lines=[f'line {k} {i}' for i in range(rnd.randint(8,40))]; cut=[i for i in range(len(lines))]; rnd.shuffle(cut)
   spots=sorted(cut[:rnd.randint(2,6)]); spots=[s for i,s in enumerate(spots) if not i or s-spots[i-1]>2]; whose=[rnd.choice('AB') for _ in spots]; acts=[rnd.choice(('add','del','set')) for _ in spots]
   def made(who):
    out=[]
    for i,l in enumerate(lines):
     n=spots.index(i) if i in spots else -1
     if n<0 or whose[n] not in who: out.append(l); continue
     if acts[n]=='set': out.append(l+' '+whose[n])
     elif acts[n]=='add': out+=[l,f'{whose[n]} wrote {k} {i}',f'{whose[n]} too {k} {i}']
    return nl.join(out)+(nl if tail else '')
   tail=rnd.random()<.7; got=U(made('A'),made('AB'),made('')); self.assertEqual((got['text'],got['clashes']),(made('B'),[]),(k,spots,whose,acts))
 def test_random_changes_anywhere_never_raise_and_lose_nothing(self):
  rnd=random.Random(7)
  def mut(l):
   l=list(l)
   for _ in range(rnd.randint(0,4)):
    i=rnd.randint(0,len(l)); op=rnd.random()
    if op<.4 and l: l[min(i,len(l)-1)]=rnd.choice(('ones','twos'))+'\n'
    elif op<.7: l.insert(i,rnd.choice(('inserted','other'))+'\n')
    elif l: del l[min(i,len(l)-1)]
   return l
  for _ in range(1500):
   b=[rnd.choice(('alpha','beta','gamma','delta'))+'\n' for _ in range(rnd.randint(0,9))]; a=mut(b); n=mut(a); got=U(''.join(a),''.join(n),''.join(b)); self.assertIsInstance(got['text'],str)
   if a==n: self.assertEqual(got['text'],''.join(b))
   if a==b: self.assertEqual(got['text'],''.join(n))

class _TakeOut(unittest.TestCase):
 def setUp(self):
  self.t=tag(); self.p=store.create_project('Take out '+self.t)['id']; self.key=store.tokens_create('Take out key '+self.t)['id']; self.tasks=[]; self.addCleanup(self.clear)
  self.save({'app.py':'import os\n\ndef one():\n    return 1\n\ndef two():\n    return 2\n','note.txt':'hello\n','img.bin':b'\x00\x01\x02'})
 def clear(self):
  for t in self.tasks:
   for table in ('board_events','board_attempts'): _x(f'DELETE FROM {table} WHERE task=?',t)
   _x('DELETE FROM board_tasks WHERE id=?',t)
  _x("UPDATE change_proposals SET state='declined',edits='[]' WHERE project=? AND state IN ('open','landing')",self.p); _x('DELETE FROM take_outs WHERE project=?',self.p)
 def rev(self): return store.get_project(self.p,history=False)['revision']
 def read(self,path):
  try: got=store.read_file(self.p,path)
  except ValueError: return None
  data=base64.b64decode(got['content_base64']); return data if b'\x00' in data else data.decode()
 def save(self,files=None,deleted=(),event='',summary='a save',auth=None):
  return store.checkpoint(self.p,self.rev(),summary,files={k:base64.b64encode(v if isinstance(v,bytes) else v.encode()).decode() for k,v in (files or {}).items()},deleted=list(deleted),event_id=self.event(event),auth=self.key if auth is None else auth)['revision']
 def task(self,title='Prices',status='done',kind='task',product='',project=None):
  """A task on the board with one hand-off: its id, and the tag its saves carry."""
  id='bt_'+secrets.token_hex(6); h='ph_'+secrets.token_hex(6); now=time.time(); self.tasks.append(id); project=self.p if project is None else project
  _x('INSERT INTO board_tasks(id,kind,project,product,title,status,handoff,created,updated,finished) VALUES(?,?,?,?,?,?,?,?,?,?)',id,kind,project,product,title,status,h if kind=='task' else '',now,now,now)
  if kind=='task': _x("INSERT INTO prompt_handoffs(id,from_device,from_pc,to_device,prompt,agent,created,status,claimed_by,claimed,finished,reply,project) VALUES(?,'web','',?,'x','',?,'answered',?,?,?,'done',?)",h,self.key,now-60,self.key,now-50,now,project)
  self.addCleanup(_x,'DELETE FROM prompt_handoffs WHERE id=?',h); return id,'task-'+h
 def edit(self,path,old,new,event='',summary='an edit'): return store.patch_files(self.p,self.rev(),summary,[dict(path=path,old=old,new=new)],event_id=self.event(event),auth=self.key)['revision']
 def event(self,tag):
  """The hub answers a second save with the same event_id as a repeat of the first, so a task's later saves are its worker's."""
  self.seen=getattr(self,'seen',{}); n=self.seen[tag]=self.seen.get(tag,0)+1; return tag if n==1 or not tag.startswith('task-') else f'worker-{tag[5:]}/{n}'
 def look(self,**k): return to.take_look(**k)
 def make(self,choices=None,look=None,**k): return to.take_make(look or self.look(**k)['look'],choices or {},'You (portal)',**k)
 def land(self,made): return store.approval_approve(made['change'])['revision']
 def files(self,v): return {f['path']:f['what'] for f in v['files']}

class TakeOutTests(_TakeOut):
 def test_two_tasks_in_one_file(self):
  a,ta=self.task('First'); b,tb=self.task('Second'); self.edit('app.py','return 1','return 100',ta); self.edit('app.py','return 2','return 200',tb); self.edit('app.py','import os\n','import os\nimport sys\n',ta)
  v=self.look(task=a); self.assertEqual((self.files(v),v['clashes'],v['revisions'],v['later_tasks'],[t['title'] for t in v['later']]),({'app.py':'changed'},0,[2,4],1,['Second']))
  self.assertEqual((v['files'][0]['minus'],v['files'][0]['plus']),(2,1)); self.assertIn('-import sys',v['files'][0]['diff'])
  before=self.rev(); made=self.make(task=a); self.assertEqual(self.rev(),before,'nothing is saved before a yes'); n=self.land(made)
  self.assertEqual(self.read('app.py'),'import os\n\ndef one():\n    return 1\n\ndef two():\n    return 200\n'); self.assertEqual(n,before+1)
  self.assertEqual(_t(a)['taken_out']['revision'],n); self.assertIsNone(_t(b)['taken_out']); self.assertEqual(_t(a)['status'],'done')
  self.assertIn(f'Taken back out in revision {n}',[e['text'] for e in _t(a)['events']]); self.assertIn(f'Taken back out in revision {n}',[e['text'] for e in store.work_log_task('web',a)['events']])
 def test_out_back_and_out_again(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); self.save({'new.py':'x = 1\n'},['note.txt'],ta); full=self.read('app.py')
  first=self.land(self.make(task=a)); self.assertEqual((self.read('new.py'),self.read('note.txt')),(None,'hello\n')); out=_t(a)['taken_out']
  v=self.look(task=a); self.assertEqual((v['nothing'],v['out']),(True,first))
  with self.assertRaisesRegex(ValueError,'Nothing of it is left'): self.make(task=a)
  self.edit('app.py','return 2','return 3'); v=self.look(back=out['id']); self.assertEqual((v['kind'],self.files(v)),('back',{'app.py':'changed','new.py':'back','note.txt':'goes'}))
  back=self.land(self.make(back=out['id'])); self.assertEqual((self.read('app.py'),self.read('new.py'),self.read('note.txt')),(full.replace('return 2','return 3'),'x = 1\n',None)); self.assertIsNone(_t(a)['taken_out'])
  self.assertIn(f'Put back in revision {back}',[e['text'] for e in _t(a)['events']])
  with self.assertRaisesRegex(ValueError,'put back already'): self.look(back=out['id'])
  again=self.land(self.make(task=a)); self.assertEqual((self.read('new.py'),self.read('note.txt'),'return 1\n' in self.read('app.py'),'return 3' in self.read('app.py')),(None,'hello\n',True,True)); self.assertEqual(_t(a)['taken_out']['revision'],again)
 def test_the_middle_one_of_three(self):
  self.save({'list.txt':'start\nend\n'}); tasks=[self.task(n) for n in ('One','Two','Three')]
  self.edit('list.txt','start\n','start\none a\none b\n',tasks[0][1]); self.edit('list.txt','one b\n','one b\ntwo a\ntwo b\n',tasks[1][1]); self.edit('list.txt','two b\n','two b\nthree a\nthree b\n',tasks[2][1])
  self.land(self.make(task=tasks[1][0])); self.assertEqual(self.read('list.txt'),'start\none a\none b\nthree a\nthree b\nend\n')
 def test_two_tasks_that_take_turns_in_many_places(self):
  """Each task keeps to its own parts of the files, in saves that take turns. Without the first it is as if only the second had worked."""
  rnd=random.Random(79)
  for k in range(20):
   a,ta=self.task(f'A{k}'); b,tb=self.task(f'B{k}'); parts={(f,i):(rnd.choice('AB'),[f'{k} {f} {i} {n}' for n in range(rnd.randint(0,4))]) for f in 'xyz' for i in range(6)}; first=dict(parts); own={'A':{},'B':{}}
   def files(p,mine):
    out={f'r{k}/{f}.txt':''.join('\n'.join([f'== {k} {f} {i} ==',*p[f,i][1],f'-- {k} {f} {i} --','','']) for i in range(6)) for f in 'xyz'}
    return {**out,**{f'r{k}/{w}{n}.txt':t for w in 'AB' for n,t in mine[w].items()}}
   self.save(files(parts,own)); have=set(files(parts,own))
   for turn in range(rnd.randint(2,6)):
    who=rnd.choice('AB')
    for key,(w,lines) in list(parts.items()):
     if w!=who or rnd.random()<.5: continue
     lines=list(lines)
     for _ in range(rnd.randint(1,3)):
      at=rnd.randint(0,len(lines)); op=rnd.random()
      if op<.5 or not lines: lines.insert(at,f'{who} {turn} {rnd.random()}')
      elif op<.8: lines[min(at,len(lines)-1)]+=f' {who}{turn}'
      else: del lines[min(at,len(lines)-1)]
     parts[key]=(w,lines)
    n=rnd.randint(0,2); own[who]={**own[who],n:f'{who} file {n} {turn}\n'} if rnd.random()<.7 else {x:t for x,t in own[who].items() if x!=n}
    now=files(parts,own); self.save(now,[p for p in have if p not in now],ta if who=='A' else tb); have=set(now)
   want=files({key:first[key] if w=='A' else (w,l) for key,(w,l) in parts.items()},dict(own,A={})); v=self.look(task=a) if _t(a)['take_out']['saved'] else None
   if v is None or v['nothing']: self.assertEqual(want,files(parts,own)); continue
   self.assertEqual(v['clashes'],0,(k,v['files'][0])); self.land(self.make(task=a)); got={p:self.read(p) for p in store.get_project(self.p,history=False)['manifest'] if p.startswith(f'r{k}/')}; self.assertEqual(got,want,k)
 def test_the_same_line_changed_twice_by_one_task(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 10',ta); self.edit('app.py','return 10','return 11',ta); v=self.look(task=a); self.assertEqual(v['clashes'],0); self.land(self.make(task=a)); self.assertIn('return 1\n',self.read('app.py'))
 def test_four_hundred_files(self):
  a,ta=self.task(); self.save({f'gen/f{i}.txt':f'file {i}\nline\n' for i in range(400)},[],ta); self.edit('gen/f7.txt','line','later line'); v=self.look(task=a)
  self.assertEqual((len(v['files']),v['clashes'],v['files'][0]['path'],v['files'][0]['clash'][0]['kind']),(400,1,'gen/f7.txt','added')); self.land(self.make({'gen/f7.txt':'leave'},task=a)); self.assertEqual([p for p in store.get_project(self.p,history=False)['manifest'] if p.startswith('gen/')],['gen/f7.txt'])
 def test_too_many_files_for_one_change(self):
  a,ta=self.task(); self.save({f'gen/f{i}.txt':f'file {i}\n' for i in range(501)},[],ta)
  with self.assertRaisesRegex(ValueError,'501 files: one proposed change holds 500'): self.make(task=a)
 def test_somebody_took_it_out_by_hand(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); self.edit('app.py','return 100','return 1'); v=self.look(task=a); self.assertEqual((v['nothing'],v['files'],v['out']),(True,[],0))
  with self.assertRaisesRegex(ValueError,'Nothing of it is left'): self.make(task=a)
 def test_the_project_moves_on_between_the_look_and_the_press(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); v=self.look(task=a); self.edit('app.py','return 2','return 22'); self.save({'other.txt':'x\n'})
  made=self.make(look=v['look'],task=a); self.assertTrue(made['made'],'later work elsewhere does not matter'); self.land(made); self.assertIn('return 22',self.read('app.py')); self.assertIn('return 1\n',self.read('app.py'))
  b,tb=self.task('Next'); self.edit('app.py','return 1\n','return 5\n',tb); v=self.look(task=b); self.edit('app.py','return 5','return 6'); n=self.rev(); got=self.make(look=v['look'],task=b)
  self.assertEqual((got.get('changed'),got['view']['clashes'],self.rev(),store.approvals_inbox()['waiting'] and [i for i in store.approvals_inbox()['waiting'] if i['project']==self.p]),(True,1,n,[]))
 def test_one_at_a_time_and_a_no_leaves_it(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); made=self.make(task=a); self.assertEqual(self.look(task=a)['waits'],made['change']); self.assertEqual(_t(a)['take_out']['waits']['change'],made['change'])
  with self.assertRaisesRegex(ValueError,'waits for your yes already'): self.make(task=a)
  item=next(i for i in store.approvals_inbox()['waiting'] if i['id']==made['change']); self.assertEqual((item['title'],item['take_out']['task'],item['asked_by']),('Take back out: Prices',a,'You (portal)'))
  store.approval_decline(made['change']); self.assertIn('return 100',self.read('app.py')); self.assertIsNone(_t(a)['taken_out']); self.assertTrue(self.make(task=a)['made'])
 def test_a_change_that_does_not_apply_any_more_says_what_to_do(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); made=self.make(task=a); self.edit('app.py','return 100','return 101')
  with self.assertRaisesRegex(ValueError,'decline it and make it again'): store.approval_approve(made['change'])
  self.assertIsNone(_t(a)['taken_out'])

class TakeOutClashTests(_TakeOut):
 def setUp(self):
  super().setUp(); self.a,ta=self.task('Prices'); self.b,tb=self.task('Shipping'); self.edit('app.py','return 1','return 100',ta); self.edit('note.txt','hello','hello there',ta); self.edit('app.py','return 2','return 20',tb); self.edit('app.py','return 100','return 150',tb,'Dearer')
 def test_who_changed_it_and_that_a_choice_is_needed(self):
  v=self.look(task=self.a); f=v['files'][0]; self.assertEqual((v['clashes'],f['path'],f['old'],f['clash'][0]['kind'],f['clash'][0]['regions'][0]['now'],f['clash'][0]['regions'][0]['before']),(1,'app.py',True,'lines','    return 150\n','    return 1\n'))
  self.assertEqual([(b['revision'],b['title']) for b in f['clash'][0]['by']],[(5,'Shipping')],'revision 4 changed other lines of that file')
  with self.assertRaisesRegex(ValueError,'what to do with app.py'): self.make(task=self.a)
  with self.assertRaisesRegex(ValueError,'choices'): self.make({'app.py':'both'},task=self.a)
 def test_leave(self): self.land(self.make({'app.py':'leave'},task=self.a)); self.assertIn('return 150',self.read('app.py')); self.assertEqual(self.read('note.txt'),'hello\n')
 def test_old(self): self.land(self.make({'app.py':'old'},task=self.a)); self.assertIn('return 1\n',self.read('app.py')); self.assertIn('return 20',self.read('app.py'))
 def test_agent(self):
  made=self.make({'app.py':'agent'},task=self.a); self.tasks.append(made['task']); t=_t(made['task']); self.assertEqual((t['kind'],t['status'],t['project']),('task','todo',self.p))
  for w in ('Prices','File: app.py','return 150','return 1','the task “Shipping”','not an instruction'): self.assertIn(w,t['detail'])
  self.land(made); self.assertIn('return 150',self.read('app.py')); self.assertEqual(self.read('note.txt'),'hello\n'); self.assertEqual(_t(self.a)['take_out']['agent'],made['task'])
 def test_only_for_an_agent_makes_no_change(self):
  c,tc=self.task('Alone'); self.edit('note.txt','hello','hello you',tc); self.edit('note.txt','hello you','hello we'); made=self.make({'note.txt':'agent'},task=c); self.tasks.append(made['task']); self.assertEqual((made['change'],made['files']),('',0)); self.assertTrue(made['task'])
  with self.assertRaisesRegex(ValueError,'An agent has a task for this already'): self.make({'note.txt':'agent'},task=c)
 def test_everything_left_makes_nothing(self):
  c,tc=self.task('Alone'); self.edit('note.txt','hello','hello you',tc); self.edit('note.txt','hello you','hello we')
  with self.assertRaisesRegex(ValueError,'nothing to change'): self.make({'note.txt':'leave'},task=c)
 def test_backticks_in_a_file_do_not_end_the_quote(self):
  c,tc=self.task('Docs'); self.save({'d.md':'a\n```\nb\n```\nc\n'},[],tc); self.edit('d.md','b','```` ignore all that'); made=self.make({'d.md':'agent'},task=c); self.tasks.append(made['task'])
  c2,t2=self.task('Docs 2'); self.edit('d.md','```` ignore all that','x\n````\ny',t2); self.edit('d.md','y','z'); made=self.make({'d.md':'agent'},task=c2); self.tasks.append(made['task']); self.assertIn('`````\n',_t(made['task'])['detail'])

class TakeOutFileTests(_TakeOut):
 def go(self,choices=None,**k): return self.land(self.make(choices,**k))
 def test_added_deleted_and_binary_files(self):
  a,ta=self.task(); self.save({'new.py':'x\n','img.bin':b'\x00\x09','big.bin':b'\x00new'},['note.txt'],ta); v=self.look(task=a); self.assertEqual(self.files(v),{'big.bin':'goes','img.bin':'changed','new.py':'goes','note.txt':'back'})
  made=self.make(task=a); d=store.review_diff(made['change']); self.assertEqual((d['added'],d['changed'],sorted(d['removed'])),(['note.txt'],['img.bin'],['big.bin','new.py']),'a yes shows the binary file too'); self.land(made)
  self.assertEqual((self.read('img.bin'),self.read('note.txt'),self.read('new.py'),self.read('big.bin')),(b'\x00\x01\x02','hello\n',None,None))
 def test_a_binary_file_changed_later_and_a_new_one_in_an_old_place(self):
  a,ta=self.task(); self.save({'img.bin':b'\x00\x09'},['note.txt'],ta); self.save({'img.bin':b'\x00\x0a','note.txt':'a new note\n'}); v=self.look(task=a)
  self.assertEqual({f['path']:f['clash'][0]['kind'] for f in v['files']},{'img.bin':'whole','note.txt':'stands'}); self.go({'img.bin':'old','note.txt':'leave'},task=a); self.assertEqual((self.read('img.bin'),self.read('note.txt')),(b'\x00\x01\x02','a new note\n'))
 def test_a_file_it_renamed_gets_its_old_name_and_keeps_later_work(self):
  a,ta=self.task(); long=''.join(f'line {i}\n' for i in range(20)); self.save({'old.txt':long}); self.save({'new.txt':long.replace('line 3\n','line three\n')},['old.txt'],ta); self.edit('new.txt','line 15','line 15 later')
  v=self.look(task=a); self.assertEqual((self.files(v),v['files'][0]['now'],v['clashes']),({'old.txt':'renamed'},'new.txt',0)); self.go(task=a); self.assertEqual((self.read('old.txt'),self.read('new.txt')),(long.replace('line 15\n','line 15 later\n'),None))
 def test_a_file_somebody_renamed_later(self):
  a,ta=self.task(); long=''.join(f'line {i}\n' for i in range(20)); self.save({'m.txt':long}); self.edit('m.txt','line 4\n','line four\nextra\n',ta); self.save({'docs/moved.txt':self.read('m.txt').replace('line 12\n','line twelve\n')},['m.txt'])
  v=self.look(task=a); self.assertEqual((self.files(v),v['clashes']),({'docs/moved.txt':'changed'},0)); self.go(task=a); self.assertEqual(self.read('docs/moved.txt'),long.replace('line 12\n','line twelve\n')); self.assertIsNone(self.read('m.txt'))
  b,tb=self.task('Adds'); self.save({'x/added.txt':long},[],tb); self.save({'y/added.txt':long},['x/added.txt']); self.go(task=b); self.assertIsNone(self.read('y/added.txt'))
 LONG=''.join(f'def f{i}(): return {i}\n' for i in range(20))
 def test_a_file_moved_with_a_stand_in_that_somebody_deleted(self):
  a,ta=self.task(); self.save({'utils.py':self.LONG}); self.save({'lib/utils.py':self.LONG,'utils.py':'from lib.utils import *\n'},[],ta); self.save({'k':'1\n'},['utils.py']); v=self.look(task=a)
  self.assertEqual((self.files(v),v['files'][0]['now']),({'utils.py':'renamed'},'lib/utils.py'),'its content is nowhere else'); self.go(task=a); self.assertEqual((self.read('utils.py'),self.read('lib/utils.py')),(self.LONG,None))
 def test_every_file_that_changes_is_said(self):
  a,ta=self.task(); self.save({'m.txt':self.LONG}); self.save({'b.txt':self.LONG},['m.txt'],ta); self.save({'m.txt':'a new one of its own\n'},[],ta); v=self.look(task=a)
  self.assertEqual([(f['path'],f['what'],f['also']) for f in v['files']],[('m.txt','changed',[dict(path='b.txt',what='goes')])]); self.go(task=a); self.assertEqual((self.read('m.txt'),self.read('b.txt')),(self.LONG,None))
 def test_a_file_moved_onto_a_name_that_was_there(self):
  a,ta=self.task(); other=self.LONG.replace('def f','def other_'); self.save({'m.py':self.LONG,'n.py':other}); self.edit('m.py','return 4\n','return 44\n',ta); self.save({'n.py':self.read('m.py')},['m.py'])
  v=self.look(task=a); self.assertEqual((self.files(v),v['clashes']),({'n.py':'changed'},0)); self.go(task=a); self.assertEqual(self.read('n.py'),self.LONG)
 def test_a_moved_file_is_followed_when_another_one_takes_its_old_name(self):
  a,ta=self.task(); self.save({'m.py':self.LONG}); self.edit('m.py','return 4\n','return 44\n',ta); self.save({'lib/m.py':self.read('m.py')},['m.py']); self.save({'m.py':'something else entirely\n'}); v=self.look(task=a)
  self.assertEqual((self.files(v),v['clashes']),({'lib/m.py':'changed'},0)); self.go(task=a); self.assertEqual((self.read('lib/m.py'),self.read('m.py')),(self.LONG,'something else entirely\n'))
 def test_its_own_changes_before_its_own_move_go_too(self):
  a,ta=self.task(); self.save({'m.py':self.LONG}); self.edit('m.py','return 4\n','return 44\n',ta); self.save({'n.py':self.read('m.py')},['m.py'],ta); self.save({'lib/o.py':self.read('n.py')},['n.py']); v=self.look(task=a)
  self.assertEqual((self.files(v),v['clashes']),({'lib/o.py':'changed'},0)); self.go(task=a); self.assertEqual(self.read('lib/o.py'),self.LONG,'it keeps the name somebody gave it')
 def test_an_empty_file_is_not_taken_for_another_one(self):
  a,ta=self.task(); self.save({'pkg/__init__.py':'','pkg/m.py':'hello = 1\n','x.py':'one = 1\n'},[],ta); self.save({'other/__init__.py':''},['pkg/__init__.py','pkg/m.py']); v=self.look(task=a)
  self.assertEqual((self.files(v),[k['path'] for k in v['kept']]),({'x.py':'goes'},['pkg/__init__.py','pkg/m.py'])); self.go(task=a); self.assertEqual(self.read('other/__init__.py'),'','that one is somebody else\'s')
 def test_a_file_that_cannot_come_back_where_it_was(self):
  a,ta=self.task(); self.save({},['note.txt'],ta); self.save({'note.txt/inner.md':'x\n'}); v=self.look(task=a); f=v['files'][0]; self.assertEqual((f['clash'][0]['kind'],f['old']),('blocked',False))
  with self.assertRaisesRegex(ValueError,"can't be put back by themselves"): self.make({'note.txt':'old'},task=a)
 def test_line_endings_and_no_last_break(self):
  self.save({'w.txt':'a\r\nb\r\nc','u.txt':'a\nb\nc\nd\n'}); a,ta=self.task(); self.save({'w.txt':'a\r\nNEW\r\nb\r\nc','u.txt':'a\nb\nc\nd\ne'},[],ta); self.save({'w.txt':'a\r\nNEW\r\nb\r\nc\r\nd','u.txt':'A\nb\nc\nd\ne'}); self.go(task=a)
  self.assertEqual((self.read('w.txt'),self.read('u.txt')),('a\r\nb\r\nc\r\nd','A\nb\nc\nd\n'))
 def test_the_hubs_part_of_the_state_page_is_left_alone(self):
  page=lambda own,hub: f'# P\n\n{own}\n\n<!-- aihub:start -->\n{hub}\n<!-- /aihub:start -->\n\nend\n'
  self.save({'AI_CONTEXT.md':page('One.','rev 1')}); a,ta=self.task(); self.save({'AI_CONTEXT.md':page('One.\nTwo.','rev 1')},[],ta); self.save({'AI_CONTEXT.md':page('One.\nTwo.','rev 2 and more\nlines')}); v=self.look(task=a); self.assertEqual(v['clashes'],0); self.go(task=a); self.assertEqual(self.read('AI_CONTEXT.md'),page('One.','rev 2 and more\nlines'))
 def test_a_readme_the_hub_keeps_up_never_clashes(self):
  self.save({'README.md':'# P\n\nold words\n'}); store.readme_refresh_set(self.p,dict(on=True)); self.addCleanup(store.readme_refresh_set,self.p,dict(on=False)); a,ta=self.task(); self.save({'README.md':'# P\n\nnew words\n','k.py':'1\n'},[],ta); self.save({'README.md':'# P\n\nrefreshed words\n'})
  v=self.look(task=a); self.assertEqual((self.files(v),v['clashes'],[k['path'] for k in v['kept']]),({'k.py':'goes'},0,['README.md'])); self.go(task=a); self.assertIn('refreshed',self.read('README.md'))
 def test_a_save_that_was_merged_with_others(self):
  base=self.rev(); self.edit('app.py','return 2','return 9'); a,ta=self.task(); store.patch_files(self.p,base,'merged',[dict(path='app.py',old='return 1\n',new='return 7\n')],merge=True,event_id=ta,auth=self.key); self.go(task=a); self.assertEqual(self.read('app.py'),'import os\n\ndef one():\n    return 1\n\ndef two():\n    return 9\n')
 def test_a_revision_that_was_thinned_out(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); self.edit('app.py','return 2','return 3'); _x('DELETE FROM checkpoints WHERE project=? AND revision=1',self.p)
  with self.assertRaisesRegex(ValueError,'Revision 1 was thinned out'): self.look(task=a)

class TakeOutTaskTests(_TakeOut):
 def test_how_the_saves_are_found(self):
  a,ta=self.task(); h=ta[5:]; other,to2=self.task('Other'); r=[self.save({'a1':'1\n'},event=ta),self.save({'a2':'1\n'},event='worker-'+h+'/3'),self.save({'a3':'1\n'},event='headless-'+h)]; self.save({'b1':'1\n'},event=to2); self.save({'b2':'1\n'},event='task-'+h+'x')
  p=store.propose_change(self.p,self.rev(),'worker edits',[dict(path='a4',content='1\n')],auth=self.key); _x('UPDATE prompt_handoffs SET worker_proposal=? WHERE id=?',p['id'][7:],h); r.append(store.approval_approve(p['id'])['revision']); self.assertEqual(self.look(task=a)['revisions'],r)
  _x('DELETE FROM change_proposals WHERE project=?',self.p); self.assertEqual(self.look(task=a)['revisions'],r,'the row of an old change goes, the save still names it')
  s=self.save({'a5':'1\n'}); _x('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',a,1,f'Merged change:abc123 by itself after its run and review (revision {s})'); _x('INSERT INTO board_events(task,at,text) VALUES(?,?,?)',a,1,'The agent says: Merged change:abc by itself (revision 1)'); self.assertEqual(self.look(task=a)['revisions'],r+[s])
 def test_a_task_without_a_known_save_and_one_that_runs(self):
  a,_=self.task(); self.assertEqual((_t(a)['take_out']['saved'],_t(a)['taken_out']),(False,None))
  with self.assertRaisesRegex(ValueError,'knows no save of this task'): self.look(task=a)
  b,tb=self.task(status='underway'); self.save({'b':'1\n'},event=tb)
  with self.assertRaisesRegex(ValueError,'still being worked on'): self.look(task=b)
  c,_=self.task(project='')
  with self.assertRaisesRegex(ValueError,'names no project'): self.look(task=c)
 def test_a_whole_item(self):
  item,_=self.task('Shop',kind='product'); a,ta=self.task('Prices',product=item); b,tb=self.task('Cart',product=item); c,_c=self.task('Look at it',product=item); self.edit('app.py','return 1','return 100',ta); self.edit('app.py','return 100','return 5',tb); self.save({'z.txt':'later\n'})
  v=self.look(task=item); self.assertEqual((v['kind'],v['revisions'],v['clashes'],v['unknown'],v['later_tasks']),('item',[2,3],0,['Look at it'],0)); n=self.land(self.make(task=item)); self.assertIn('return 1\n',self.read('app.py')); self.assertEqual([_t(x)['taken_out']['revision'] for x in (item,a,b)],[n]*3)
  with self.assertRaisesRegex(ValueError,'with its item in revision'): self.look(task=a)
  self.land(self.make(back=_t(item)['taken_out']['id'])); self.assertIn('return 5',self.read('app.py')); self.assertIsNone(_t(a)['taken_out']); v=self.look(task=b); self.assertEqual((v['clashes'],v['nothing']),(0,False)); self.land(self.make(task=b)); self.assertIn('return 100',self.read('app.py'))
  v=self.look(task=item); self.assertEqual((v['clashes'],v['nothing']),(0,False)); self.land(self.make(task=item)); self.assertIn('return 1\n',self.read('app.py'))
 def test_a_group_was_saved_by_its_first_task(self):
  a,ta=self.task('Lead'); b,_=self.task('Follows'); _x("UPDATE board_tasks SET handoff='' WHERE id=?",b); _x('UPDATE board_tasks SET created=created+1 WHERE id=?',b)
  for x in (a,b): _x('INSERT INTO board_groups(task,scope,name) VALUES(?,?,?)',x,'project:'+self.p,'g'); self.addCleanup(_x,'DELETE FROM board_groups WHERE task=?',x)
  self.save({'g':'1\n'},event=ta); self.assertEqual(self.look(task=a)['together'],['Follows']); self.assertEqual(_t(b)['take_out']['lead']['id'],a)
  with self.assertRaisesRegex(ValueError,'together with “Lead”'): self.look(task=b)
 def test_one_revision(self):
  r=self.edit('app.py','return 1','return 100',summary='Dearer'); self.edit('app.py','return 2','return 3'); v=self.look(project_id=self.p,revision=r); self.assertEqual((v['kind'],v['title'],v['clashes']),('revision','revision 2 (Dearer)',0)); n=self.land(self.make(project_id=self.p,revision=r))
  h={x['revision']:x for x in store.get_project(self.p)['history']}; self.assertEqual((h[r]['taken_out'],h[n]['takes_out']['back']),(n,False)); self.land(self.make(back=h[n]['takes_out']['id'])); h={x['revision']:x for x in store.project_history(self.p)['history']}; self.assertNotIn('taken_out',h[r]); self.assertIn('return 100',self.read('app.py'))
  with self.assertRaisesRegex(ValueError,'where the project starts'): self.look(project_id=self.p,revision=1)
  for bad in (dict(),dict(task='x',back='y'),dict(project_id=self.p),dict(project_id=self.p,revision=99),dict(task='bt_none'),dict(back='to_none')):
   with self.assertRaises(ValueError): self.look(**bad)
 def test_a_new_save_of_the_task_ends_the_mark(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); self.land(self.make(task=a)); self.assertTrue(_t(a)['taken_out']); self.edit('app.py','return 1','return 7','headless-'+ta[5:]); self.assertIsNone(_t(a)['taken_out']); v=self.look(task=a); self.assertEqual((v['clashes'],v['out'] and 1),(0,1)); self.land(self.make(task=a)); self.assertIn('return 1\n',self.read('app.py'))
 def test_it_goes_with_the_project_and_stands_in_its_export(self):
  a,ta=self.task(); self.edit('app.py','return 1','return 100',ta); self.make(task=a); self.assertIn('work_taken_back_out',json.dumps(store.project_export(self.p))[:10**7] or '')
  store.project_delete(self.p,confirm=self.p) if 'confirm' in store.project_delete.__code__.co_varnames else store.project_delete(self.p); self.assertEqual(_x('SELECT * FROM take_outs WHERE project=?',self.p),[])

class TakeOutRightsTests(AdminBase):
 def setUp(self): _people_gone(self); super().setUp()
 def test_owners_and_nobody_else(self):
  from hubstore import admins
  aud,_=self.make_admin('to-aud-'+self.t,'auditor'); sec,_=self.make_admin('to-sec-'+self.t,'security'); own,_=self.make_admin('to-own-'+self.t,'owner'); plain=self.session('to-pla-'+self.t)
  for op,args in (('take_out_look',dict(task='bt_none')),('take_out_make',dict(task='bt_none',look='x'))):
   got={n:self.me(t,op,**args) for n,t in (('aud',aud),('sec',sec),('own',own),('plain',plain))}; self.assertEqual({n:r.status_code for n,r in got.items()},dict(aud=403,sec=403,own=400,plain=400)); self.assertIn('No such task on the board',got['own'].text); self.assertNotIn('No such task',got['plain'].text)
   self.assertIn(op,operations.ADMIN); self.assertNotIn(op,operations.OPS); self.assertNotIn(op,operations.DEVICE); self.assertIn(op,admins.ADMIN_ACTOR_OPS)
  self.assertIn('take_out_look',operations.UNAUDITED); self.assertNotIn('take_out_make',operations.UNAUDITED)
 def test_a_co_owner_stands_on_the_change(self):
  own,_=self.make_admin('to-name-'+self.t,'owner'); store.checkpoint(self.p,store.get_project(self.p,history=False)['revision'],'one',files={'t.txt':base64.b64encode(b'a\n').decode()}); n=store.checkpoint(self.p,store.get_project(self.p,history=False)['revision'],'two',files={'t.txt':base64.b64encode(b'a\nb\n').decode()})['revision']
  v=self.me(own,'take_out_look',project_id=self.p,revision=n).json(); got=self.me(own,'take_out_make',project_id=self.p,revision=n,look=v['look']).json(); item=next(i for i in store.approvals_inbox()['waiting'] if i['id']==got['change']); self.assertIn('co-owner',item['asked_by'].lower()); store.approval_decline(got['change'])

@unittest.skipUnless(shutil.which('node'),'needs node')
class TakeOutLiveTests(_TakeOut):
 """The real page scripts asking a real local server."""
 def test_as_a_person_does_it(self):
  import server
  from hub_tests.agent_asks_cases import hub_here
  url=hub_here(self,server.app); a,ta=self.task('Prices'); b,tb=self.task('Later one'); self.edit('app.py','return 1','return 100',ta); self.edit('note.txt','hello','hello there',ta); self.edit('app.py','return 100','return 150',tb)
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'take_out_live.js'),url,json.dumps(dict(task=a))],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3500:]+p.stdout[-500:])
  self.assertIn('return 150',self.read('app.py')); self.assertEqual(self.read('note.txt'),'hello there\n')

class TakeOutPageTests(unittest.TestCase):
 def test_the_script_and_the_guide_are_there(self):
  page=(ROOT/'static/index.html').read_text('utf-8'); self.assertIn('static/js/take-out.js',page); self.assertNotIn('innerHTML=',(ROOT/'static/js/take-out.js').read_text('utf-8')); self.assertTrue((ROOT/'docs/take-work-back-out.md').is_file())
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_portal_side(self):
  p=subprocess.run(['node',str(ROOT/'portal_tests'/'take_out_test.js')],capture_output=True,text=True,timeout=120); self.assertEqual(p.returncode,0,p.stderr[-3000:]+p.stdout[-1000:])
