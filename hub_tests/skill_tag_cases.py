"""Purpose tags of the skill store: how they are generated, declared, stored, searched and refreshed (hubstore/skill_tags.py)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (the shared namespace test_hub.py used to have)
from hub_tests.skill_fixtures import skill_files

def body_md(name, desc, body):
 return '---\nname: %s\ndescription: %s\n---\n%s\n' % (name, desc, body)

class SkillTagTests(unittest.TestCase):
 def test_classify_picks_the_purpose(self):
  cls = store.skill_tags_classify
  self.assertEqual(cls('xss-scanner', 'Finds XSS and SQL injection vulnerabilities in web apps and writes a security report.')[0], 'security')
  self.assertEqual(cls('threejs-scene', 'Builds 3D scenes with Three.js, WebGL shaders and textures.')[0], 'graphics')
  self.assertEqual(cls('scanpy-helper', 'Analyzes single-cell RNA-seq data and gene expression with Scanpy.')[0], 'science')
  self.assertIn('animation', cls('page-motion', 'Adds page transitions and scroll animations with GSAP and easing curves.'))
  self.assertEqual(cls('reverser', 'Reverses strings.'), ['other'])
  for name, desc in (('long-list', 'React, Vue, Svelte, CSS, Docker, Kubernetes, pandas, SQL, LLM agents, prompts, Figma, typography, unit tests, debugging.'),):
   self.assertLessEqual(len(cls(name, desc)), store.MAX_TAGS)
 def test_words_from_other_fields_and_other_skills_do_not_count(self):
  cls = store.skill_tags_classify
  primer = cls('primer-design', 'Designs PCR primers for qPCR assays.')
  self.assertIn('science', primer); self.assertNotIn('design', primer)  # "design" in a lab sense is not UI design
  charts = cls('chart-kit', 'Draws React dashboards and charts with Recharts. Prefer threejs-webgl for 3D scenes, WebGL shaders and textures.')
  self.assertIn('data', charts); self.assertNotIn('graphics', charts)  # the clause that points at another skill is not this one's purpose
  triage = cls('alert-triage', "Triages SIEM security alerts. Don't use for writing documentation, slides or blog posts.")
  self.assertEqual(triage, ['security'])
 def test_the_body_supports_or_supplies_tags(self):
  cls = store.skill_tags_classify
  self.assertEqual(cls('helper-x', 'Helps with tasks.'), ['other'])
  self.assertIn('devops', cls('helper-x', 'Helps with tasks.', body_md('helper-x', 'Helps with tasks.', 'Run it with Docker and Kubernetes; deploy the containers to the cluster.')))
  self.assertEqual(cls('deck-helper', 'Builds slides.'), ['writing'])  # a lone hint beats Other
  desc = 'Deploys Docker containers to Kubernetes and builds slides.'
  self.assertEqual(cls('ship-it', desc), ['devops'])  # one word beside a clear purpose is not enough on its own
  self.assertEqual(cls('ship-it', desc, body_md('ship-it', desc, 'Writes a pptx presentation.')), ['devops', 'writing'])
 def test_declared_tags_come_first_and_unknown_words_are_ignored(self):
  inline = body_md('decl-a', 'Reverses strings.', 'body').replace('---\nname', '---\ntags: [Security, web, nonsense]\nname')
  self.assertEqual(store.skill_tags_for('decl-a', 'Reverses strings.', {'SKILL.md': inline}), ['security', 'web'])
  listed = body_md('decl-b', 'Draws React charts with Recharts and D3.', 'body').replace('\n---\nbody', '\ntags:\n  - hardware\n  - "Data & ML"\n---\nbody')
  tags = store.skill_tags_for('decl-b', 'Draws React charts with Recharts and D3.', {'SKILL.md': listed})
  self.assertEqual(tags[:2], ['hardware', 'data']); self.assertIn('web', tags); self.assertNotIn('other', tags)
  self.assertLessEqual(len(store.skill_tags_for('decl-c', 'x', {'SKILL.md': body_md('decl-c', 'x', 'b').replace('---\nname', '---\ntags: web, design, data, code, devops\nname')})), store.MAX_TAGS)
 def test_publish_tags_and_search_catalog_get_and_delete_carry_them(self):
  r = store.skill_publish('tagged-xss', skill_files('tagged-xss', 'Finds XSS and SQL injection vulnerabilities and writes a security report.'), author='a')
  self.assertEqual(r['tags'][0], 'security')
  self.assertEqual(store.skill_publish('tagged-plain', skill_files('tagged-plain', 'Reverses strings.'), author='a')['tags'], ['other'])
  for found in (store.skill_search('', tag='security', limit=100), store.skill_search('tag:security', limit=100), store.skill_search('', tag='Security', limit=100)):
   names = [h['name'] for h in found]
   self.assertIn('tagged-xss', names); self.assertNotIn('tagged-plain', names)
   self.assertTrue(all('security' in h['tags'] for h in found))
  self.assertEqual([h['name'] for h in store.skill_search('xss tag:security')], ['tagged-xss'])
  self.assertEqual(store.skill_search('xss', tag='security,web'), [])  # several tags must all match
  self.assertIn('tagged-plain', [h['name'] for h in store.skill_search('reverses', tag='other')])
  with self.assertRaises(ValueError) as err: store.skill_search('tag:nonsense')
  self.assertIn('security', str(err.exception))  # the error lists the tags
  self.assertEqual([s for s in store.skill_catalog() if s['name'] == 'tagged-xss'][0]['tags'][0], 'security')
  self.assertEqual(store.skill_get('tagged-xss')['tags'][0], 'security')
  counts = {t['id']: t for t in store.skill_tags_list()}
  self.assertGreaterEqual(counts['security']['skills'], 1); self.assertEqual(counts['security']['label'], 'Security')
  store.skill_delete('tagged-xss'); store.skill_delete('tagged-plain')
  with store.connect() as c: self.assertEqual(c.execute("SELECT count(*) FROM skill_tags WHERE name IN ('tagged-xss','tagged-plain')").fetchone()[0], 0)
 def test_a_new_version_is_tagged_again(self):
  store.skill_publish('retag-me', skill_files('retag-me', 'Reverses strings.'), author='a')
  self.assertEqual(store.skill_get('retag-me')['tags'], ['other'])
  store.skill_publish('retag-me', skill_files('retag-me', 'Builds Docker containers and Kubernetes deployments on a cluster.'), author='a')
  self.assertEqual(store.skill_get('retag-me')['tags'][0], 'devops')
  store.skill_delete('retag-me')
 def test_refresh_tags_untagged_and_outdated_skills_and_forgets_removed_ones(self):
  store.skill_publish('refresh-me', skill_files('refresh-me', 'Finds XSS and injection vulnerabilities in a security audit.'), author='a')
  with store.connect() as c:
   c.execute("UPDATE skill_tags SET tags='[\"hub\"]',rules=? WHERE name='refresh-me'", (store.RULES - 1,))
   c.execute("INSERT OR REPLACE INTO skill_tags VALUES('gone-skill','[\"web\"]',?)", (store.RULES,))
  self.assertGreaterEqual(store.skill_tags_refresh()['tagged'], 1)
  self.assertEqual(store.skill_get('refresh-me')['tags'][0], 'security')
  with store.connect() as c:
   self.assertIsNone(c.execute("SELECT 1 FROM skill_tags WHERE name='gone-skill'").fetchone())
   c.execute("DELETE FROM skill_tags WHERE name='refresh-me'")  # a skill stored by an older release has no tags yet
  store.skill_tags_refresh(); self.assertEqual(store.skill_get('refresh-me')['tags'][0], 'security')
  self.assertEqual(store.skill_tags_refresh()['tagged'], 0)  # nothing left to do
  self.assertGreater(store.skill_tags_refresh(force=True)['tagged'], 0)
  store.skill_delete('refresh-me')
 def test_tag_ids_and_labels(self):
  self.assertEqual(store.skill_tag_id('Web dev'), 'web'); self.assertEqual(store.skill_tag_id(' SECURITY '), 'security')
  with self.assertRaises(ValueError): store.skill_tag_id('nope')
  ids = [t for t, _l, _w in store.SKILL_TAGS]
  self.assertEqual(len(ids), len(set(ids)))
  for tag in ids + ['other']: self.assertIn(tag, store.skill_search.__doc__)  # agents read the tag list in the tool's help
 def test_the_rules_compile_and_match_whole_words(self):
  self.assertIn('web', store.skill_tags_classify('css-helper', 'Fixes CSS.'))
  self.assertNotIn('web', store.skill_tags_classify('notes', 'Keeps a discussion of uiux.'))  # "css" inside "discussion" is not CSS
class SkillTagServerTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  from starlette.testclient import TestClient
  import server
  cls.http = TestClient(server.app)
  reader = store.tokens_create('tag reader'); store.key_policy(reader['id'], True, True)
  cls.hr = {'Authorization': 'Bearer ' + reader['token']}
  cls.web = {'Authorization': 'Bearer web-secret', 'X-AI-Request': '1', 'Origin': 'https://hub.test'}
 def rpc(self, headers, op, **args): return self.http.post('/api/rpc', json={'op': op, 'args': args}, headers=headers)
 def test_read_only_keys_and_the_portal_can_filter_by_tag(self):
  store.skill_publish('rpc-tagged', skill_files('rpc-tagged', 'Finds XSS and injection vulnerabilities in a security audit.'), author='a')
  r = self.rpc(self.hr, 'skill_search', query='', tag='security', limit=100); self.assertEqual(r.status_code, 200, r.text)
  self.assertIn('rpc-tagged', [s['name'] for s in r.json()])
  self.assertEqual(self.rpc(self.hr, 'skill_search', query='tag:nonsense').status_code, 400)
  r = self.rpc(self.hr, 'skill_tags_list'); self.assertEqual(r.status_code, 200, r.text); self.assertIn('security', [t['id'] for t in r.json()])
  cat = self.rpc(self.web, 'skill_catalog').json(); self.assertEqual([s for s in cat if s['name'] == 'rpc-tagged'][0]['tags'][0], 'security')
  store.skill_delete('rpc-tagged')
