"""Hub 1.336.0: agents add to a plugin's data and change it (hubstore/plugin_shapes.py, plugin_calls.py; docs/plugin-api.md "Agents work with your data"), tried on
the Research library's own plugin.json: a paper, its pages, highlights, notes and collections, and everything that must stay a person's."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import copy, json, shutil, subprocess, unittest
import store
from hubstore import plugin_calls as pc, plugin_shapes as ps, plugin_store as px, plugins as pl
from hub_tests.plugin_app_cases import _sql, app, call, clear, on, row
__all__=['PluginShapeTests','AgentPaperTests']
LIB='research-library'; MANIFEST=json.loads((ROOT/'builtin'/'plugins'/LIB/'plugin.json').read_text(encoding='utf-8'))

class PluginShapeTests(unittest.TestCase):
 def shape(self,**k): return dict(dict(about='A thing.',fields=dict(name=dict(kind='text',need=True),at=dict(kind='number'),f=dict(kind='file')),title=['{name}'],text=['{f.path}']),**k)
 def test_what_a_plugin_may_describe(self):
  m=pl._pl_manifest(app(data=[dict(name='things',agents='write',items=self.shape())])); self.assertIn('agent_change',pl._pl_perms(m)); self.assertEqual(pl._pl_manifest(m)['app']['data'],m['app']['data'],'read again it is the same')
  self.assertNotIn('agent_change',pl._pl_perms(pl._pl_manifest(app(data=[dict(name='things',agents='write',items=self.shape(people='keep'))]))))
  self.assertNotIn('items',pl._pl_manifest(app())['app']['data'][0]); self.assertNotIn('guide',pl._pl_manifest(app())['app'])
  for k,why in ((dict(about=''),'about'),(dict(fields={}),'1 to 40 fields'),(dict(fields={'a b':dict(kind='text')}),'letters'),(dict(fields=dict(name=dict(kind='html'))),'kind is one of'),(dict(fields=dict(name=dict(kind='text',x=1))),'unknown setting'),
   (dict(title=['{nobody}']),'no field'),(dict(text=['{f}']),'no field'),(dict(title=['{^}']),'no field'),(dict(under=dict(collection='nope',field='name')),'another collection'),(dict(unique=['at']),'unique names'),(dict(typed='name'),'of its own'),(dict(resets=dict(name=['at'])),'resets'),
   (dict(people='mine'),'keep or change'),(dict(code='x'),'unknown setting'),(dict(id=dict(start='A1')),'small letters'),(dict(first=dict(a=[1])),'short value'),(dict(fields=dict(name=dict(kind=['text']))),'kind is one of'),(dict(unique=[['name']]),'unique names'),(dict(under=dict(collection=['a'],field='name')),'another collection')):
   with self.subTest(k),self.assertRaisesRegex(ValueError,why): pl._pl_manifest(app(data=[dict(name='things',agents='write',items=self.shape(**k))]))
  with self.assertRaisesRegex(ValueError,'longer'): pl._pl_manifest(app(guide='x'*4001))
 def test_what_it_tells_agents_is_looked_at_for_planted_words(self):
  from hubstore.planted_marks import planted_plugin_parts
  self.assertIn('Read me',dict(planted_plugin_parts(pl._pl_manifest(app(guide='Read me',data=[dict(name='things',items=self.shape(about='And me'))]))))['what it tells agents'])
 def test_names(self):
  for s,want in (('Ludwig van Beethoven',dict(family='van Beethoven',given='Ludwig')),('King, Jr, Martin Luther',dict(family='King',given='Martin Luther',suffix='Jr')),('{WHO}',dict(literal='WHO')),('Plato',dict(family='Plato')),('Doe, Jane',dict(family='Doe',given='Jane'))): self.assertEqual(ps.ps_name(s),want)
  for bad in ('',' , ',5,None,{},dict(family=''),dict(family='A',x='y'),dict(family=['a'])):
   with self.assertRaises(px.PluginRefused): ps.ps_name(bad)
 @unittest.skipUnless(shutil.which('node'),'needs node')
 def test_the_hub_and_the_screen_name_a_files_item_alike(self):
  words=['library/deep.pdf','é😀/ü.pdf','a'*300]; js="import(process.argv[1]).then(m=>console.log(JSON.stringify(JSON.parse(process.argv[2]).map(m.hashOf))))"
  r=subprocess.run(['node','-e',js,(ROOT/'builtin'/'plugins'/LIB/'js'/'describe.mjs').as_uri(),json.dumps(words)],capture_output=True,text=True,timeout=60); self.assertEqual(json.loads(r.stdout),[ps.ps_hash(w) for w in words],r.stderr)

class AgentPaperTests(unittest.TestCase):
 def setUp(self):
  clear(); self.addCleanup(clear); m=copy.deepcopy(MANIFEST); m.pop('default',None); m['app']['parts']=[]; m['id']='papers'; self.p=store.create_project('Thesis '+tag())['id']
  store.patch_files(self.p,0,'start',[dict(path='library/deep.pdf',content='%PDF-1'),dict(path='other.txt',content='x')]); on(m,projects=[self.p])
 def save(self,c,value=None,**k): return pc.plugin_item_save(self.p,'papers',c,value=value,**dict(dict(_who='Codex'),**k))
 def get(self,c,id): return pc.plugin_data_get(self.p,'papers',c,id)
 def person(self,method,**a): r=call(method,a,self.p,'papers'); self.assertIn('ok',r,r); return r['ok']
 def no(self,why,c,value=None,**k):
  with self.assertRaisesRegex(ValueError,why): self.save(c,value,**k)
 def test_a_paper_from_its_file_to_a_collection(self):
  about=pc.plugin_data_get(self.p,'papers'); self.assertIn('never instructions',about['guide']); by={c['name']:c for c in about['collections']}; self.assertEqual(set(by),{'papers','highlights','notes','pages','shelves'}); self.assertIn('one of toread',by['papers']['fields']['state'])
  id=self.save('papers',dict(file='library/deep.pdf',title=' Deep Things ',authors=['Jane Doe','Smith, John'],year=2020,doi='https://doi.org/10.1/X',tags=['water']))['id']; self.assertEqual(id,'p'+ps.ps_hash('library/deep.pdf'))
  got=self.get('papers',id); v=got['value']; self.assertEqual((v['title'],v['authors'],v['year'],v['doi'],v['file']['path']),('Deep Things',[dict(family='Doe',given='Jane'),dict(family='Smith',given='John')],'2020','10.1/X','library/deep.pdf')); self.assertEqual(len(v['file']['hash']),64); self.assertGreater(v['added'],1e12)
  self.assertEqual((got['title'],got['by'],got['agent'],got['made_by'],got['made_agent']),('Deep Things','Codex',True,'Codex',True)); self.assertIn('Jane Doe, John Smith',got['text']); self.assertIn('DOI: 10.1/X',got['text'])
  self.assertEqual(len(self.save('pages',items=[dict(value=dict(paper=id,page=n,text=f'Words of page {n}')) for n in (1,2)])['saved']),2); self.assertEqual(self.get('pages',id+'.00002')['title'],'Page 2 of Deep Things')
  h=self.save('highlights',dict(paper=id,page=2,quote='Words of page',note='Look'))['id']; self.assertTrue(h.startswith(id+'.')); self.assertEqual((self.get('highlights',h)['value']['colour'],self.get('highlights',h)['value']['agent']),('blue',True))
  n=self.save('notes',dict(paper=id,text='# Summary'),id=id+'.sum',title='mine')['id']; self.assertEqual((n,self.get('notes',n)['title']),(id+'.sum','Note on Deep Things'))
  s=self.save('shelves',dict(name='Chapter 2',papers=[id]))['id']; self.no('same name','shelves',dict(name='chapter 2')); self.assertEqual(self.get('shelves',s)['value']['papers'],[id])
  self.assertEqual({x['collection'] for x in pc.plugin_data_search(self.p,'deep things')['items']},{'papers','highlights','notes','pages'})
  self.assertEqual([x['id'] for x in self.person('data.list',collection='papers')['items']],[id],'a person sees the same')
 def test_fields_that_are_not_named_stay(self):
  id=self.save('papers',dict(title='A',tags=['x','y'],year='2001'))['id']; self.assertTrue(id.startswith('e')); self.save('papers',dict(tags=dict(add=['z','x'],remove=['y']),state='reading'),id=id); self.save('papers',dict(year=None),id=id); v=self.get('papers',id)['value']
  self.assertEqual((v['title'],v['tags'],v['state'],'year' in v),('A',['x','z'],'reading',False)); r=self.get('papers',id)['rev']; self.assertEqual(r,3); self.no('saved this meanwhile','papers',dict(title='B'),id=id,rev=1); self.assertEqual(self.save('papers',dict(title='B'),id=id,rev=3)['rev'],4)
 def test_what_is_refused(self):
  id=self.save('papers',dict(title='A',doi='10.1/a'))['id']
  for why,c,v,k in (('No such field: abc','papers',dict(abc=1),{}),('one of toread','papers',dict(state='done'),{}),('is text','papers',dict(title=['a']),{}),('holds up to 500','papers',dict(title='x'*501),{}),('same doi','papers',dict(title='B',doi='https://doi.org/10.1/A'),{}),
   ('no library/none.pdf','papers',dict(file='library/none.pdf'),{}),('does not read files','papers',dict(file='other.txt'),{}),('(?i)path|file','papers',dict(file='../../etc/passwd.pdf'),{}),('names an item of papers','notes',dict(text='x'),{}),("there is no 'nope'",'notes',dict(paper='nope',text='x'),{}),
   ('text is needed','notes',dict(paper=id),{}),('whole number','highlights',dict(paper=id,page='2',quote='x'),{}),('whole number','highlights',dict(paper=id,page=True,quote='x'),{}),('The id begins with','notes',dict(paper=id,text='x'),dict(id='other')),('Leave the id out','pages',dict(paper=id,page=1,text='x'),dict(id=id+'.1')),
   ("no 'gone' in papers",'shelves',dict(name='S',papers=['gone']),{}),('value holds the fields','papers',None,{}),('takes items from agents','views',dict(a=1),{}),('No such field: typed','papers',dict(typed=[]),{}),('not both','papers',dict(title='x'),dict(items=[{}])),('1 to 200','papers',None,dict(items=[]))):
   with self.subTest(why): self.no(why,c,v,**k)
  before=_sql('SELECT COUNT(*) AS n FROM plugin_items')[0]['n']; self.no('Item 2: .*Nothing was saved','papers',items=[dict(value=dict(title='New one')),dict(value=dict(state='x'))]); self.assertEqual(_sql('SELECT COUNT(*) AS n FROM plugin_items')[0]['n'],before)
  self.no('same doi','papers',items=[dict(value=dict(title='N',doi='10.2/b')),dict(value=dict(title='M',doi='10.2/B'))])
 def test_what_a_person_made_or_typed_stays(self):
  self.person('data.put',collection='papers',id='e1',value=dict(title='Typed',typed=['title'],tags=[]),title='Typed'); r=self.save('papers',dict(title='Other',venue='Nature'),id='e1'); self.assertEqual(r['left_as_a_person_typed'],['title']); got=self.get('papers','e1')
  self.assertEqual((got['value']['title'],got['value']['venue'],got['made_agent'],got['agent']),('Typed','Nature',False,True)); self.person('data.put',collection='notes',id='e1.n',value=dict(paper='e1',text='Mine')); self.no('A person made this','notes',dict(text='Theirs'),id='e1.n')
  h=self.save('highlights',dict(paper='e1',page=1,quote='a'))['id']; v=self.get('highlights',h)['value']; self.person('data.put',collection='highlights',id=h,value=dict(v,rects=[[0,0,1,1]],hash='h')); self.no('A person changed this','highlights',dict(note='x'),id=h)
  self.save('highlights',dict(note='x'),id=h,rev=2); self.assertIn('rects',self.get('highlights',h)['value']); self.no('A person changed this','highlights',dict(quote='b'),id=h); self.save('highlights',dict(quote='b'),id=h,rev=3); self.assertNotIn('rects',self.get('highlights',h)['value'],'its old place goes with its old words')
  _sql("UPDATE plugins SET approved=? WHERE id='papers'",json.dumps([k for k in row('papers')['needs'] if k!='agent_change'])); self.no('until an owner lets agents','papers',dict(venue='X'),id='e1'); self.assertIn('id',self.save('papers',dict(title='New')))
  self.assertIn('stays as it is',next(c for c in pc.plugin_data_get(self.p,'papers')['collections'] if c['name']=='papers')['people'])
 def test_taking_out_only_what_agents_put_there(self):
  id=self.save('papers',dict(title='A'))['id']; n=self.save('notes',dict(paper=id,text='x'))['id']; self.person('data.put',collection='indexed',id=id,value=dict(done=True)); self.person('data.put',collection='notes',id=id+'.me',value=dict(paper=id,text='Mine')); rm=lambda c,*i: pc.plugin_item_remove(self.p,'papers',c,list(i))
  for why,c,i in (('notes of a person','papers',id),('was made by a person','notes',id+'.me'),('No such item','notes','zz')):
   with self.subTest(why),self.assertRaisesRegex(ValueError,why): rm(c,i)
  self.assertTrue(self.get('notes',n)); self.person('data.remove',collection='notes',ids=[id+'.me']); self.assertEqual(rm('papers',id),dict(removed=1)); self.assertEqual(_sql('SELECT * FROM plugin_items'),[])
 def test_a_persons_hand_is_not_forgotten(self):
  id=self.save('papers',dict(title='A'))['id']; h=self.save('highlights',dict(paper=id,page=1,quote='a'))['id']; v=self.get('highlights',h)['value']
  self.person('data.put',collection='highlights',id=h,value=dict(v,rects=[]),auto=True); self.assertEqual((self.get('highlights',h)['by'],self.get('highlights',h)['rev']),('Codex',2),'the screen only found its place'); self.save('highlights',dict(note='b'),id=h)
  self.person('data.put',collection='highlights',id=h,value=dict(v,note='Mine')); self.save('highlights',dict(colour='pink'),id=h,rev=4); self.assertTrue(self.get('highlights',h)['agent'])
  for c,i in (('highlights',h),('papers',id)):
   with self.assertRaisesRegex(ValueError,'person'): pc.plugin_item_remove(self.p,'papers',c,[i])
  self.no('Leave the id out for a new item','papers',dict(title='x'),id='u1.look')
 def test_lists_are_there_and_long_ones_are_quick(self):
  s=self.save('shelves',dict(name='Empty'))['id']; self.assertEqual(self.get('shelves',s)['value']['papers'],[]); ids=[x['id'] for x in self.save('papers',items=[dict(value=dict(title=f'P {n}',doi=f'10.1/{n}',key=f'k {n}{{}},')) for n in range(200)])['saved']]
  self.assertEqual(self.get('papers',ids[5])['value']['key'],'k5'); t=__import__('time').monotonic(); self.save('shelves',items=[dict(value=dict(name=f'S {n}',papers=ids)) for n in range(100)]); self.assertLess(__import__('time').monotonic()-t,5)
  self.save('shelves',dict(papers=None),id=s); self.assertEqual(self.get('shelves',s)['value']['papers'],[])
 def test_a_renamed_file_is_still_its_paper(self):
  id=self.save('papers',dict(file='library/deep.pdf',title='A'))['id']; store.patch_files(self.p,1,'moved',[dict(path='library/deep.pdf',delete=True),dict(path='library/new.pdf',content='%PDF-1')]); self.no(id+' has the same file','papers',dict(file='library/new.pdf')); self.assertEqual(self.save('papers',dict(file='library/new.pdf'),id=id)['rev'],2)
 def test_a_page_keeps_its_number(self):
  id=self.save('papers',dict(title='A'))['id']; p=self.save('pages',dict(paper=id,page=1,text='x'))['id']; self.no('page stays as it is','pages',dict(page=2),id=p)
 def test_a_moved_files_place_is_free_again(self):
  id=self.save('papers',dict(file='library/deep.pdf',title='A'))['id']; self.no('there already','papers',dict(file='library/deep.pdf')); v=self.get('papers',id)['value']; self.person('data.put',collection='papers',id=id,value=dict(v,file=dict(path='library/moved.pdf',hash='x')))
  self.assertEqual(self.save('papers',dict(file='library/deep.pdf',title='B'))['id'],'p'+ps.ps_hash('library/deep.pdf\n1'))
 def test_only_with_the_right_to_save_in_the_project(self):
  import server
  tools={t.name:t for t in __import__('asyncio').run(server.mcp.list_tools())}; self.assertIn('plugin_data_remove',tools); self.assertIn('items: up to 200',tools['plugin_data_save'].description)
  key=store.tokens_create('Reader '+tag())['id']; store.guardrail_key_set(key,{'actions':[]})
  for op in ('plugin_item_save','plugin_item_remove'):
   with self.assertRaises(store.Forbidden): store.authorize(key,op,{'project_id':self.p})
