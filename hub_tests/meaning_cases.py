"""Search by meaning (hub 1.132.0; hubstore/meaning.py, static/js/meaning.js, docs/meaning-search.md). The tests build a tiny model in the
model2vec format by hand (a WordPiece tokenizer.json, an 8-number table in model.safetensors), so they need no download and no new package."""
from hub_tests.skill_fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
import array, struct, tempfile
from unittest import mock
from pathlib import Path
from hubstore import meaning

# Eight "concepts": 0 machine, 1 restart, 2 animal, 3 food, 4 shipping, 5 filler, 6 money, 7 colour.
MN_WORDS={'server':(0,1.0),'hub':(0,0.9),'machine':(0,1.0),'restart':(1,1.0),'reboot':(1,0.95),'cat':(2,1.0),'kitten':(2,0.95),'dog':(2,0.9),
 'pizza':(3,1.0),'pasta':(3,0.9),'food':(3,1.0),'deploy':(4,1.0),'release':(4,0.9),'ship':(4,0.9),'invoice':(6,1.0),'bill':(6,0.9),'payment':(6,1.0),
 'red':(7,1.0),'blue':(7,0.9),'the':(5,0.3),'a':(5,0.3),'##s':(5,0.2),'##ed':(5,0.2),'##ing':(5,0.2)}
MN_SPECIAL=['[PAD]','[UNK]','[CLS]','[SEP]','[MASK]']
def mn_vocab(): return {w:i for i,w in enumerate(MN_SPECIAL+list(MN_WORDS))}
def mn_table():
 rows=[]
 for w in MN_SPECIAL+list(MN_WORDS):
  v=[0.0]*8
  if w in MN_WORDS: axis,val=MN_WORDS[w]; v[axis]=val; v[(axis+3)%8]+=0.05
  rows.append(v)
 return rows
def mn_safetensors(rows,dtype='F32',extra=None):
 flat=[x for r in rows for x in r]
 data=struct.pack(f'<{len(flat)}e',*flat) if dtype=='F16' else array.array('f',flat).tobytes()
 head={'embeddings':{'dtype':dtype,'shape':[len(rows),len(rows[0])],'data_offsets':[0,len(data)]}}
 blobs=[data]
 for name,(dt,shape,raw) in (extra or {}).items():
  at=sum(len(b) for b in blobs); head[name]={'dtype':dt,'shape':shape,'data_offsets':[at,at+len(raw)]}; blobs.append(raw)
 h=json.dumps(head).encode(); h+=b' '*((8-len(h)%8)%8)
 return struct.pack('<Q',len(h))+h+b''.join(blobs)
def mn_tokenizer(kind='WordPiece'):
 return {'version':'1.0','normalizer':{'type':'BertNormalizer','clean_text':True,'handle_chinese_chars':True,'strip_accents':None,'lowercase':True},
  'pre_tokenizer':{'type':'BertPreTokenizer'},'model':{'type':kind,'unk_token':'[UNK]','continuing_subword_prefix':'##','max_input_chars_per_word':100,'vocab':mn_vocab()}}
def mn_write(folder,dtype='F32',tokenizer=None):
 folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
 (folder/'config.json').write_text(json.dumps({'model_type':'model2vec','normalize':True,'hidden_dim':8}))
 (folder/'tokenizer.json').write_text(json.dumps(tokenizer or mn_tokenizer()))
 (folder/'model.safetensors').write_bytes(mn_safetensors(mn_table(),dtype))
 return folder

class MeaningModelTests(unittest.TestCase):
 def setUp(self): self.dir=Path(tempfile.mkdtemp(prefix='mn-model-'))
 def test_tokenizer_reads_wordpiece_like_bert(self):
  tok=meaning._Tokenizer(mn_tokenizer()); v=mn_vocab()
  self.assertEqual(tok.ids('The SERVER Restarts!'),[v['the'],v['server'],v['restart'],v['##s']])   # "!" is not in the vocabulary: dropped
  self.assertEqual(tok.ids('Réboot, kitten.'),[v['reboot'],v['kitten']])   # accents stripped, punctuation split off
  self.assertEqual(tok.ids('unknownword hub'),[v['hub']])   # a word with no pieces is unknown, and unknown pieces are dropped
  self.assertEqual(tok.ids(''),[]); self.assertEqual(len(tok.ids('hub '*600)),meaning.MEANING_TOKENS)
  with self.assertRaises(meaning.MeaningError): meaning._Tokenizer(mn_tokenizer('BPE'))
  bad=mn_tokenizer(); bad['normalizer']={'type':'Precompiled'}
  with self.assertRaises(meaning.MeaningError): meaning._Tokenizer(bad)
 def test_vectors_and_similarity_from_f32_and_f16(self):
  a=meaning.MeaningModel(mn_write(self.dir/'a')); b=meaning.MeaningModel(mn_write(self.dir/'b','F16'))
  self.assertEqual((a.rows,a.dims),(len(MN_SPECIAL)+len(MN_WORDS),8))
  q=a.embed('the server restarts'); near=a.embed('hub reboots'); far=a.embed('kitten and pizza')
  dot=lambda x,y: sum(i*j for i,j in zip(x,y))
  self.assertAlmostEqual(dot(q,q),1.0,places=5)
  self.assertGreater(dot(q,near),0.9); self.assertLess(dot(q,far),0.2)
  self.assertGreater(dot(b.embed('the server restarts'),q),0.999)   # F16 gives the same vectors
  self.assertIsNone(a.embed('nothing known here'))
  self.assertGreater(dot(meaning._mn_unpack(meaning._mn_pack(q)),q),0.999)   # kept as whole steps of 1/127, still the same direction
 def test_broken_files_are_refused(self):
  f=mn_write(self.dir/'c'); (f/'model.safetensors').write_bytes(b'\x10\x00\x00\x00\x00\x00\x00\x00{not json}')
  with self.assertRaises(meaning.MeaningError): meaning.MeaningModel(f)
  raw=mn_safetensors(mn_table()); (f/'model.safetensors').write_bytes(raw[:-40])
  with self.assertRaises(meaning.MeaningError): meaning.MeaningModel(f)
  t=mn_tokenizer(); t['model']['vocab']['extra']=999; mn_write(self.dir/'d',tokenizer=t)
  with self.assertRaises(meaning.MeaningError): meaning.MeaningModel(self.dir/'d')
 def test_weights_and_mapping_tensors(self):
  f=mn_write(self.dir/'e'); n=len(MN_SPECIAL)+len(MN_WORDS); v=mn_vocab()
  weights=array.array('f',[1.0]*n); weights[v['the']]=0.0
  mapping=array.array('i',range(n)); mapping[v['hub']]=v['cat']   # hub's vector is cat's
  (f/'model.safetensors').write_bytes(mn_safetensors(mn_table(),extra={'weights':('F32',[n],weights.tobytes()),'mapping':('I32',[n],mapping.tobytes())}))
  m=meaning.MeaningModel(f); cat=m.embed('cat')
  self.assertGreater(sum(i*j for i,j in zip(m.embed('hub'),cat)),0.999)
  self.assertGreater(sum(i*j for i,j in zip(m.embed('the cat'),cat)),0.999)   # "the" weighs nothing
 def test_parts_of_a_file(self):
  body=''.join(f'line {i} '+'x'*50+'\n' for i in range(400))
  parts=meaning._mn_parts(body)
  self.assertEqual(len(parts),meaning.MEANING_FILE_PARTS); self.assertTrue(all(len(p)<=meaning.MEANING_PART_CHARS+80 for p in parts))
  self.assertTrue(parts[0].startswith('line 0 ')); self.assertTrue(all(p.endswith('\n') for p in parts))
  self.assertEqual(meaning._mn_parts('one line'),['one line']); self.assertEqual(meaning._mn_parts('   \n'),[])
  self.assertEqual(len(meaning._mn_parts('y'*10000)),meaning.MEANING_FILE_PARTS)   # one very long line is cut too
 def test_download_stays_on_hugging_face(self):
  self.assertTrue(meaning._mn_host_ok('huggingface.co')); self.assertTrue(meaning._mn_host_ok('cdn-lfs.hf.co')); self.assertTrue(meaning._mn_host_ok('cas-bridge.xethub.hf.co'))
  self.assertFalse(meaning._mn_host_ok('huggingface.co.example.com')); self.assertFalse(meaning._mn_host_ok('evilhf.co')); self.assertFalse(meaning._mn_host_ok(None))
  with self.assertRaises(meaning.MeaningError): meaning._mn_http_get('http://huggingface.co/x',self.dir/'x',10)
  with self.assertRaises(meaning.MeaningError): meaning._mn_http_get('https://example.com/x',self.dir/'x',10)

class MeaningSearchTests(unittest.TestCase):
 """On a hub with the tiny model taken from the folder and search by meaning turned on."""
 def setUp(self):
  self.dir=Path(tempfile.mkdtemp(prefix='mn-hub-'))/'model'; mn_write(self.dir)
  self.env=os.environ.get('AI_MEANING_MODEL_DIR'); os.environ['AI_MEANING_MODEL_DIR']=str(self.dir)
  meaning._MN_MODEL.clear(); meaning._MN_CACHE.clear()
  self.t=t=tag(); self.p=store.create_project('Meaning '+t)['id']
 def tearDown(self):
  with store.connect() as c: meaning._mn_meta_set(c,'meaning_on',''); c.execute("DELETE FROM meta WHERE key IN ('meaning_model','meaning_min','meaning_last')")
  if self.env is None: os.environ.pop('AI_MEANING_MODEL_DIR',None)
  else: os.environ['AI_MEANING_MODEL_DIR']=self.env
  meaning._MN_MODEL.clear(); meaning._MN_CACHE.clear(); meaning._MN_DOWNLOAD.clear(); meaning._MN_DOWNLOAD['state']='idle'
 def turn_on(self):
  got=store.meaning_model_get('folder'); self.assertTrue(got['taken']); self.assertEqual(set(got['model']['files']),set(meaning.MEANING_FILES))
  st=store.meaning_settings_set(on=True); self.assertTrue(st['on']); self.assertTrue(st['ready']); self.assertEqual(st['model']['dims'],8)
 def test_off_until_the_owner_turns_it_on(self):
  store.memory_save(self.p,'reboot-'+self.t,'The hub reboots every night')
  self.assertIsNone(meaning.meaning_model()); self.assertEqual(meaning.meaning_hits('memory','server restarts'),[])
  self.assertEqual(store.memory_search(self.p,'server restarts'),[])   # words only, as before
  self.assertEqual(store.search_similar('server restarts'),dict(query='server restarts',on=False,hits=[]))
  e=store.search_everything('server restarts'); self.assertFalse(e['similar_on']); self.assertEqual(e['similar'],[])
  self.assertIsNone(store.meaning_index_step())
  st=store.meaning_status(); self.assertFalse(st['on']); self.assertFalse(st['ready']); self.assertIsNone(st['model'])
  with self.assertRaises(ValueError): store.meaning_settings_set(on=True)   # no model yet
  with self.assertRaises(ValueError): store.meaning_try('server')
  with self.assertRaises(ValueError): store.meaning_settings_set(min_similarity=2)
  with self.assertRaises(ValueError): store.meaning_model_get('ftp')
  with self.assertRaises(ValueError): store.meaning_model_get('download',model='../etc')
  self.assertEqual(store.meaning_settings_set(min_similarity=0.6)['min_similarity'],0.6)
 def test_memories_skills_files_and_briefs_by_meaning(self):
  t=self.t; self.turn_on()
  store.memory_save(self.p,'reboot-'+t,'The hub reboots every night'); store.memory_save(self.p,'food-'+t,'Pizza and pasta on Fridays')
  store.memory_save('','hw-pay-'+t,'Payment goes out with the bill',hub_wide=True,author='web')
  other=store.create_project('Meaning other '+t)['id']; store.memory_save(other,'other-'+t,'The machine reboots')
  rows=store.memory_search(self.p,'server restarts')   # no word in common: found by meaning, after the (no) literal matches
  names=[r['name'] for r in rows]
  self.assertIn('reboot-'+t,names); self.assertNotIn('food-'+t,names); self.assertNotIn('other-'+t,names)   # another project's memory stays there
  hit=next(r for r in rows if r['name']=='reboot-'+t); self.assertEqual(hit['match'],'meaning'); self.assertGreater(hit['similarity'],0.8)
  lit=store.memory_search(self.p,'reboots'); self.assertEqual(lit[0]['name'],'reboot-'+t); self.assertNotIn('match',lit[0])   # literal first, unchanged
  self.assertEqual(sum(r['name']=='reboot-'+t for r in lit),1)   # not listed twice
  self.assertIn('hw-pay-'+t,[r['name'] for r in store.memory_search('','invoice')])
  found=[r for r in store.memory_find(self.p,'server restarts',limit=100) if r['name']=='reboot-'+t]
  self.assertEqual(found[0]['score'],0); self.assertGreater(found[0]['similarity'],0.8)   # no word in common, found by meaning
  b=store.brief_me(self.p,'why does the server restart',max_chars=30000)
  self.assertIn('reboot-'+t,b['brief'])
  if 'food-'+t in b['brief']: self.assertLess(b['brief'].index('reboot-'+t),b['brief'].index('food-'+t))   # food only as general context, after it
  name='mn-skill-'+t; store.skill_publish(name,skill_files(name,'Ships a release to the machine. Use when asked to deploy.'),author='web')
  sk=store.skill_search('ship')   # a word match first
  self.assertIn(name,[s['name'] for s in sk])
  mean=[s for s in store.skill_search('release',limit=100)]
  self.assertIn(name,[s['name'] for s in mean])
  only=[s for s in store.skill_search('the deploy',limit=100) if s['name']==name]
  self.assertEqual(len(only),1)
  m2=[s for s in store.skill_search('deploying',limit=100) if s['name']==name]   # "deploying" is not in its text: by meaning
  self.assertEqual(m2[0]['match'],'meaning'); self.assertNotIn(name,[s['name'] for s in store.skill_search('deploying',sort='newest')])   # only in the best-match order
  save(self.p,{'ops/restart.md':'When the server restarts, wait for the health check.\n','food.md':'Pizza and pasta.\n','dist/x/server.js':'server restart\n'})
  store.memory_save(self.p,'x-'+t,'x')
  done=store.meaning_index_step(60); self.assertFalse(done['more'])
  files=meaning.meaning_hits('file','machine reboot',[self.p])
  self.assertEqual(files[0][1],'ops/restart.md'); self.assertNotIn('dist/x/server.js',[f[1] for f in files])
  b=store.brief_me(self.p,'machine reboot',max_chars=6000)
  self.assertIn('Project files that may matter',b['brief']); self.assertIn('ops/restart.md',b['brief']); self.assertIn('files',b['included'])
  everything=store.search_everything('machine reboot',limit=25,top=100)   # meaning hits are a list of their own, under the word results
  self.assertTrue(everything['similar_on'])
  self.assertNotIn('reboot-'+t,[h['name'] for h in everything['groups'].get('memories',[])])
  self.assertFalse(any(r['hit'].get('similarity') for r in everything['ranked']))
  sim=everything['similar']; self.assertEqual([s['similarity'] for s in sim],sorted((s['similarity'] for s in sim),reverse=True))
  self.assertIn('reboot-'+t,[s['hit']['name'] for s in sim if s['kind']=='memories'])
  self.assertIn('ops/restart.md',[s['hit']['path'] for s in sim if s['kind']=='files'])
  self.assertIn('reboot-'+t,[h['name'] for h in store.search_everything('reboots',kinds=['memories'],limit=25)['groups']['memories']])
  self.assertNotIn('reboot-'+t,[s['hit']['name'] for s in store.search_everything('reboots',kinds=['memories'],limit=25)['similar']])   # a word hit is not repeated
  self.assertEqual(store.search_everything('machine reboot',similar=False)['similar'],[])
  got=store.search_similar('machine reboot',['skills','memories'])
  self.assertTrue(got['on']); self.assertTrue(got['hits']); self.assertTrue(all(h['kind'] in ('skills','memories') for h in got['hits']))
  self.assertIn(name,[h['hit']['name'] for h in store.search_similar('deploying',['skills'])['hits']])
  f=store.search_similar('machine reboot',['files'],limit=3)['hits']; self.assertEqual(f[0]['hit']['path'],'ops/restart.md'); self.assertLessEqual(len(f),3)
  with self.assertRaises(ValueError): store.search_similar('x',['notes'])
  with self.assertRaises(ValueError): store.search_similar('  ')
  tried=store.meaning_try('machine reboot'); self.assertIn('reboot-'+t,[h['key'] for h in tried['hits']['memory']])
  st=store.meaning_status(); self.assertGreaterEqual(st['counts']['memory'],3); self.assertGreaterEqual(st['counts']['file'],2)
  # a changed memory gets a new vector; a deleted one loses it
  store.memory_save(self.p,'reboot-'+t,'Kittens and dogs'); self.assertNotIn('reboot-'+t,[r['name'] for r in store.memory_search(self.p,'server restarts')])
  store.memory_delete(self.p,'food-'+t); store.meaning_index_step(60)
  with store.connect() as c: self.assertIsNone(c.execute("SELECT 1 FROM meaning_vectors WHERE kind='memory' AND scope=? AND key=?",(self.p,'food-'+t)).fetchone())
  # a stricter threshold finds less
  store.meaning_settings_set(min_similarity=0.95); self.assertNotIn('hw-pay-'+t,[r['name'] for r in store.memory_search('','bill payment invoice red')])
  self.assertGreaterEqual(store.meaning_reindex()['removed'],1); self.assertEqual(store.meaning_status()['counts']['file'],0)
 def test_changed_model_files_are_refused(self):
  self.turn_on(); store.memory_save(self.p,'reboot-'+self.t,'The hub reboots')
  (self.dir/'model.safetensors').write_bytes(mn_safetensors([[0.5]*8 for _ in mn_table()]))
  meaning._MN_MODEL.clear()
  st=store.meaning_status(); self.assertFalse(st['ready']); self.assertIn('changed since it was taken',st['error'])
  self.assertEqual(store.memory_search(self.p,'server restarts'),[])   # word search goes on
  with self.assertRaises(ValueError): store.meaning_settings_set(on=True)
  self.assertFalse(store.meaning_status()['on'])
 def test_switch_off_by_environment(self):
  self.turn_on(); os.environ['AI_MEANING']='0'
  try:
   self.assertIsNone(meaning.meaning_model()); self.assertIn('AI_MEANING=0',store.meaning_status()['error'])
  finally: os.environ.pop('AI_MEANING',None)
  self.assertIsNotNone(meaning.meaning_model())
 def test_download_takes_the_three_files(self):
  fetched=[]
  src=Path(tempfile.mkdtemp(prefix='mn-src-')); mn_write(src)
  def fake(url,dest,cap):
   fetched.append(url); data=(src/url.rsplit('/',1)[1]).read_bytes(); Path(dest).write_bytes(data); return len(data)
  for f in meaning.MEANING_FILES: (self.dir/f).unlink()
  with mock.patch.object(meaning,'_mn_http_get',fake):
   started=store.meaning_model_get('download'); self.assertTrue(started['started'])
   for _ in range(100):
    if meaning._MN_DOWNLOAD.get('state')!='running': break
    time.sleep(0.05)
  self.assertEqual(meaning._MN_DOWNLOAD['state'],'done',meaning._MN_DOWNLOAD)
  self.assertEqual(fetched,[f'https://huggingface.co/{meaning.MEANING_DEFAULT_MODEL}/resolve/main/{f}' for f in meaning.MEANING_FILES])
  st=store.meaning_status(); self.assertEqual(st['model']['id'],meaning.MEANING_DEFAULT_MODEL); self.assertEqual(st['model']['source'],'download')
  self.assertTrue(all(st['folder_files'].values()))
  def broken(url,dest,cap): raise meaning.MeaningError('huggingface.co answered 404')
  with mock.patch.object(meaning,'_mn_http_get',broken):
   store.meaning_model_get('download',model='someone/other-model',revision='v1')
   for _ in range(100):
    if meaning._MN_DOWNLOAD.get('state')!='running': break
    time.sleep(0.05)
  self.assertEqual(meaning._MN_DOWNLOAD['state'],'failed'); self.assertIn('404',meaning._MN_DOWNLOAD['error'])
  self.assertEqual(store.meaning_status()['model']['id'],meaning.MEANING_DEFAULT_MODEL)   # the model taken before stays
  os.environ['AI_DEMO']='1'
  try:
   with self.assertRaises(ValueError): store.meaning_model_get('download')
  finally: os.environ.pop('AI_DEMO',None)
 def test_portal_operations_and_roles(self):
  from hubweb import operations
  for op in ('meaning_status','meaning_try','meaning_settings_set','meaning_model_get','meaning_reindex','search_similar'): self.assertIn(op,operations.ADMIN)
  self.assertIn('search_similar',operations.UNAUDITED)
  self.assertIn('meaning_status',operations.UNAUDITED); self.assertNotIn('meaning_settings_set',operations.UNAUDITED)
  from hubstore import admins
  self.assertIn('meaning_status',admins.ROLE_OPS['auditor']); self.assertIn('meaning_try',admins.ROLE_OPS['security'])
  self.assertFalse(any('meaning_settings_set' in ops or 'meaning_model_get' in ops for ops in admins.ROLE_OPS.values()))   # owners only
  html=Path('static/index.html').read_text(); self.assertLess(html.index('js/meaning.js'),html.index('js/settings-page.js'))
  js=Path('static/js/meaning.js').read_text(); self.assertIn('meaning_status',js); self.assertIn('meaningBuild',Path('static/js/settings-page.js').read_text())
