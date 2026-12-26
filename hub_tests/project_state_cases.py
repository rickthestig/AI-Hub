"""Living project state (hubstore/project_state.py): the state page, the history archive, merging pending notes (now, on save, on deploy), and
memory freshness (hubstore/memory.py: used, reviewed, stale)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import store
from hubstore import project_state as ps
__all__=['ProjectStateTests','MemoryFreshnessTests','ProjectStateMcpTests']
PAGE='# Demo state\n\nState: LIVE.\n\n## Recent changes\n<!-- aihub:recent -->\n- 2026-01-01: Older change (in docs/history.md)\n<!-- /aihub:recent -->\n\n## Open items\n- one\n'
NOTE_A='# Feature A (pending merge into AI_CONTEXT.md)\n\nState: SAVED.\n- did A\n'
NOTE_B='# Feature B - 2026-12-01\n\n- did B\n'
def text(p,path,rev=None): return base64.b64decode(store.read_file(p,path,rev)['content_base64']).decode()
class ProjectStateTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http=TestClient(server.app)
  cls.web={'Authorization':'Bearer web-secret','X-AI-Request':'1','Origin':'https://hub.test'}
 def project(self,files=None):
  p=store.create_project('State '+tag())['id']; save(p,files or {'AI_CONTEXT.md':PAGE,'code.py':'x=1\n'},'start'); return p
 def rpc(self,op,h,**a): return self.http.post('/api/rpc',json={'op':op,'args':a},headers=h)
 def test_state_reads_page_notes_latest_and_memories(self):
  p=self.project(); save(p,{'docs/pending/a.md':NOTE_A},'note A',next_steps='Next: B')
  s=store.project_state(p)
  self.assertEqual((s['state']['file'],s['state']['exists'],s['state']['too_long']),('AI_CONTEXT.md',True,False)); self.assertIn('State: LIVE',s['state']['text'])
  self.assertEqual(s['notes'],[{'path':'docs/pending/a.md','title':'Feature A','bytes':len(NOTE_A)}])
  self.assertEqual((s['latest']['revision'],s['latest']['summary'],s['latest']['next_steps']),(2,'note A','Next: B')); self.assertEqual([r['revision'] for r in s['recent']],[1])
  self.assertEqual(s['settings']['merge'],'off'); self.assertFalse(s['archive']['exists'])
  self.assertEqual([m for m in s['memories']['stale'] if m['project_id']==p],[])
  store.project_state_configure(p,state_limit=500); self.assertFalse(store.project_state(p)['state']['too_long'])
  save(p,{'AI_CONTEXT.md':PAGE+'x'*600},'long'); self.assertTrue(store.project_state(p)['state']['too_long'])
  empty=store.create_project('Empty '+tag())['id']; e=store.project_state(empty)
  self.assertEqual((e['state']['exists'],e['latest'],e['notes']),(False,None,[]))
 def test_merge_now_builds_archive_recent_block_and_removes_notes(self):
  p=self.project(); save(p,{'docs/pending/a.md':NOTE_A},'note A')
  with store.connect() as c: c.execute('UPDATE checkpoints SET created=created-86400 WHERE project=? AND revision=2',(p,))   # A is older than B
  save(p,{'docs/pending/b.md':NOTE_B,'docs/pending/notes.bin':'ignored: not .md'},'note B')
  r=store.project_notes_merge(p,by='web')
  self.assertEqual((r['merged'],r['revision']),(['docs/pending/b.md','docs/pending/a.md'],4))   # newest first
  m=store.get_project(p,history=False)['manifest']
  self.assertNotIn('docs/pending/a.md',m); self.assertNotIn('docs/pending/b.md',m); self.assertIn('docs/pending/notes.bin',m); self.assertIn('code.py',m)
  archive=text(p,'docs/history.md')
  self.assertTrue(archive.startswith('# History: State ')); self.assertIn(ps.HISTORY_MARK,archive)
  self.assertLess(archive.index('# Feature B'),archive.index('# Feature A')); self.assertNotIn('pending merge',archive)
  page=text(p,'AI_CONTEXT.md'); block=page.split(ps.RECENT_OPEN)[1].split(ps.RECENT_CLOSE)[0].strip().splitlines()
  self.assertEqual(len(block),3); self.assertTrue(block[0].endswith(': Feature B (in docs/history.md)')); self.assertTrue(block[1].endswith(': Feature A (in docs/history.md)')); self.assertIn('Older change',block[2])
  self.assertIn('## Open items',page)
  meta=store.get_project(p,history=False)['checkpoint']; self.assertTrue(meta['summary'].startswith('Merged 2 pending notes into docs/history.md: Feature B')); self.assertEqual(meta['device'],'AI Hub')
  self.assertEqual(store.project_notes_merge(p),{'merged':[],'revision':None})   # nothing left
  save(p,{'docs/pending/c.md':'# Feature C\n- did C\n'},'note C'); store.project_state_configure(p,recent=2)
  store.project_notes_merge(p); archive=text(p,'docs/history.md')
  self.assertLess(archive.index(ps.HISTORY_MARK),archive.index('# Feature C')); self.assertLess(archive.index('# Feature C'),archive.index('# Feature B'))   # new entries go right after the mark
  self.assertEqual(len(text(p,'AI_CONTEXT.md').split(ps.RECENT_OPEN)[1].split(ps.RECENT_CLOSE)[0].strip().splitlines()),2)
  self.assertEqual(store.project_state(p)['notes'],[{'path':'docs/pending/notes.bin','title':'notes.bin','bytes':len('ignored: not .md')}] if False else [])   # a .bin is not a note
 def test_merge_keeps_notes_with_open_actions(self):
  p=self.project()   # 1.161.0 (December 20 review, item 4): an open action is never archived blind
  save(p,{'docs/pending/done.md':'# Done thing\n\n- shipped\n','docs/pending/open.md':'# Open thing\n\n- [ ] try it on a real computer\n',
          'docs/pending/next.md':'# Next thing\n\nNext: copy the gate script on eg-server\n','docs/pending/settled.md':'# Settled\n\nBlockers: none\n'},'notes')
  r=store.project_notes_merge(p)
  self.assertEqual(sorted(r['merged']),['docs/pending/done.md','docs/pending/settled.md']); self.assertEqual(r['kept'],['docs/pending/next.md','docs/pending/open.md'])
  m=store.get_project(p,history=False)['manifest']; self.assertIn('docs/pending/open.md',m); self.assertIn('docs/pending/next.md',m)
  self.assertEqual(store.project_notes_merge(p),{'merged':[],'revision':None,'kept':['docs/pending/next.md','docs/pending/open.md']})
  tidy=store.project_context_tidy(p); self.assertEqual(sorted(a['path'] for a in tidy['open_actions']),r['kept'])   # the preview and the merge agree
  self.assertEqual(sorted(store.project_notes_merge(p,include_open=True)['merged']),r['kept'])
  self.assertIn('try it on a real computer',text(p,'docs/history.md'))
  with self.assertRaises(ValueError): store.project_notes_merge(p,include_open='yes')
 def test_brief_me_reads_living_state(self):
  from hubstore import briefing
  self.assertEqual([x['name'] for x in briefing.SOURCES][:7],['rules','unsaved','state','start','impact','living','memories'])   # unsaved: what is not saved yet (1.277.0)   # rules: Rules for agents (1.263.0)   # start: the start page (1.123.0); impact: the impact map (1.124.0)
  p=self.project(); save(p,{'docs/pending/a.md':'# Billing export\n\n- the export now writes CSV\n'},'note A')
  store.project_notes_merge(p); save(p,{'docs/pending/b.md':'# Login fix\n\n- sessions last a week\n'},'note B')
  b=store.brief_me(p,'csv export billing',sources=['living'])
  self.assertIn('## Living project state',b['brief']); self.assertIn('Not merged yet: Login fix',b['brief']); self.assertIn('History: Billing export',b['brief'])
  self.assertNotIn('History:',store.brief_me(p,'',sources=['living'])['brief'])   # history only when it matches the task
  full=store.brief_me(p,'csv export billing')['brief']
  self.assertLess(full.index('## Project state'),full.index('## Living project state')); self.assertEqual(full.count('State: LIVE'),1)   # AI_CONTEXT.md once
  store.project_state_configure(p,state_file='docs/STATE.md'); save(p,{'docs/STATE.md':'# Now\n\nState: ELSEWHERE\n'},'own page')
  self.assertIn('State: ELSEWHERE',store.brief_me(p,'anything',sources=['living'])['brief'])
 def test_merge_waits_for_the_newest_revision(self):
  p=self.project(); save(p,{'docs/pending/a.md':NOTE_A},'note A'); save(p,{'code.py':'x=2\n'},'later')
  with store.connect() as c:
   c.execute('BEGIN IMMEDIATE'); r=ps._merge(c,p,2,'')
  self.assertEqual(r['merged'],[]); self.assertIn('no longer the newest',r['skipped'])
 def test_merge_on_save_and_on_deploy_follow_settings(self):
  device=store.tokens_create('home '+tag()); h={'Authorization':'Bearer '+device['token']}
  p=self.project()
  self.assertEqual(self.rpc('project_state_configure',h,project_id=p,merge='on_save').status_code,200)
  self.assertEqual(self.rpc('checkpoint',h,project_id=p,base_revision=1,summary='with a note',files={'docs/pending/a.md':enc(NOTE_A)}).json()['revision'],2)
  self.assertEqual(store.get_project(p,history=False)['revision'],3)   # merged right after the save
  self.assertNotIn('docs/pending/a.md',store.get_project(p,history=False)['manifest'])
  q=self.project(); store.project_state_configure(q,merge='on_deploy'); store.home_set(q,device['id'])
  save(q,{'docs/pending/b.md':NOTE_B},'note B')
  self.assertEqual(store.get_project(q,history=False)['revision'],2)   # nothing merged before the deploy
  claimed=[t for t in self.rpc('tasks_claim',h).json() if t['project']==q]
  self.assertEqual(self.rpc('tasks_report',h,task_id=claimed[-1]['id'],status='failed',result='deploy failed').status_code,200)
  self.assertEqual(store.get_project(q,history=False)['revision'],2)   # a failed deploy merges nothing
  save(q,{'code.py':'x=3\n'},'retry'); claimed=[t for t in self.rpc('tasks_claim',h).json() if t['project']==q]
  self.assertEqual(self.rpc('tasks_report',h,task_id=claimed[-1]['id'],status='done',result='Pulled revision 2 -> 3').status_code,200)
  qp=store.get_project(q,history=False); self.assertEqual(qp['revision'],4); self.assertNotIn('docs/pending/b.md',qp['manifest'])
  self.assertTrue(any(t['revision']==4 for t in store.tasks_list(q)))   # the merge is a revision like any other: the home applies it too
 def test_automatic_merge_waits_for_the_last_part_of_a_save(self):
  p=self.project(); store.project_state_configure(p,merge='on_save')
  for n,summary in enumerate(('Feature, part 1 of 3: note','Feature, PART 2 of 3: code'),start=2):
   files={'docs/pending/a.md':NOTE_A} if n==2 else {'code.py':'x=2\n'}
   r=store.checkpoint(p,n-1,summary,files={k:enc(v) for k,v in files.items()}); self.assertEqual(r['revision'],n)
   self.assertIsNone(store.state_after_save(p,n)['revision'])   # more parts follow: no revision between them
  self.assertEqual(store.get_project(p,history=False)['revision'],3)
  store.checkpoint(p,3,'Feature, part 3 of 3: tests',files={'t.py':enc('ok\n')})
  self.assertEqual(store.state_after_save(p,4)['revision'],5)   # after the last part
  self.assertEqual(store.project_notes_merge(p)['merged'],[])
  q=self.project(); save(q,{'docs/pending/a.md':NOTE_A},'Big change, part 1 of 2')
  self.assertEqual(store.project_notes_merge(q)['revision'],3)   # merging by hand is the caller's choice
 def test_settings_validation_defaults_and_protection(self):
  p=self.project()
  for bad in (dict(merge='always'),dict(state_file='../x.md'),dict(state_file='state.py'),dict(recent=99),dict(state_limit=10),dict(archive_file='AI_CONTEXT.md'),dict(notes_dir='.git/x')):
   with self.assertRaises(ValueError): store.project_state_configure(p,**bad)
  web=self.web
  self.assertEqual(self.rpc('project_state_defaults',web,state_file='STATE.md').status_code,200)
  try:
   self.assertEqual(store.project_state(p)['settings']['state_file'],'STATE.md')
   store.project_state_configure(p,state_file='AI_CONTEXT.md'); self.assertEqual(store.project_state(p)['settings']['state_file'],'AI_CONTEXT.md')   # the project's own wins
  finally: store.project_state_defaults(state_file='AI_CONTEXT.md')
  key=store.tokens_create('outsider '+tag()); h={'Authorization':'Bearer '+key['token']}
  self.assertEqual(self.rpc('project_state_defaults',h,merge='on_save').status_code,400)   # the defaults are the owner's
  store.project_protect(p,True)
  self.assertEqual(self.rpc('project_state_configure',h,project_id=p,merge='on_save').status_code,403)
  self.assertEqual(self.rpc('project_notes_merge',h,project_id=p).status_code,403)
  self.assertEqual(self.rpc('project_state',h,project_id=p).status_code,200)   # reading is not changing
  store.key_policy(key['id'],True,False)
  self.assertEqual(self.rpc('project_state',h,project_id=p).status_code,200)
class MemoryFreshnessTests(unittest.TestCase):
 def test_used_reviewed_and_stale(self):
  p=store.create_project('Mem '+tag())['id']; word='fresh'+tag()
  store.memory_save(p,'kept '+word,'A fact about '+word); store.memory_save(p,'idle '+word,'Never looked up'); store.memory_save('','hub '+word,'Hub-wide fact',hub_wide=True)
  with store.connect() as c:
   c.execute('UPDATE memories SET updated=updated-200*86400 WHERE project=?',(p,)); c.execute('UPDATE hub_memories SET updated=updated-200*86400 WHERE name=?',('hub '+word,))
  stale={r['name'] for r in store.memory_stale(p)['stale']}
  self.assertTrue({'kept '+word,'idle '+word,'hub '+word}<=stale)
  store.memory_search(p,'')   # listing the newest is not a use
  self.assertIn('kept '+word,{r['name'] for r in store.memory_stale(p)['stale']})
  store.memory_search(p,'a fact about '+word)   # found by a search: used
  self.assertNotIn('kept '+word,{r['name'] for r in store.memory_stale(p)['stale']})
  store.memory_review(p,'idle '+word); store.memory_review('','hub '+word,hub_wide=True)
  self.assertFalse({'kept '+word,'idle '+word,'hub '+word}&{r['name'] for r in store.memory_stale(p)['stale']})
  row=next(r for r in store.memory_catalog() if r['name']=='kept '+word); self.assertEqual((row['uses'],row['stale']),(1,False)); self.assertTrue(row['used'])
  with self.assertRaises(ValueError): store.memory_review(p,'missing '+word)
  with store.connect() as c: c.execute('UPDATE memory_marks SET used=used-200*86400,reviewed=reviewed-200*86400 WHERE scope IN (?,?)',(p,'*'))
  self.assertEqual(store.memory_settings(),{'stale_days':90})
  try:
   store.memory_settings(0); self.assertEqual(store.memory_stale(p)['stale'],[])   # 0 turns the flag off
   store.memory_settings(365); self.assertFalse({'kept '+word,'idle '+word}&{r['name'] for r in store.memory_stale(p)['stale']})
  finally: store.memory_settings(90)
  with self.assertRaises(ValueError): store.memory_settings(-1)
  store.memory_delete(p,'kept '+word); store.memory_delete('','hub '+word,hub_wide=True)   # leave no stale hub-wide memory for other tests
  with store.connect() as c: self.assertIsNone(c.execute('SELECT 1 FROM memory_marks WHERE scope=? AND name=?',(p,'kept '+word)).fetchone())
class ProjectStateMcpTests:
 """Copied onto EndToEnd (live server) by test_hub.py."""
 def test_mcp_project_state_and_merge_on_save(self):
  k=store.tokens_create('Connector: state '+tag()); h=self.mcp_headers(k['token'])
  p=store.create_project('Mcp state '+tag())['id']; save(p,{'AI_CONTEXT.md':PAGE},'start')
  self.assertFalse(self.call(h,'project_state_configure',project_id=p,merge='on_save').get('isError'))
  saved=self.call(h,'checkpoint',project_id=p,base_revision=1,summary='with a note',files={'docs/pending/a.md':enc(NOTE_A)})
  self.assertFalse(saved.get('isError'),saved)
  s=json.loads(self.call(h,'project_state',project_id=p)['content'][0]['text'])
  self.assertEqual((s['revision'],s['notes']),(3,[])); self.assertIn('Feature A',s['state']['text'])
  self.assertIn('project_state',self.mcp(h,'initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'t','version':'1'}}).json()['result'].get('instructions',''))
  r=json.loads(self.call(h,'project_notes_merge',project_id=p)['content'][0]['text']); self.assertEqual(r['merged'],[])
