"""hubstore/context_index.py: what a project's file list alone says about it. Pure summarize(manifest) over a dict of
relative path -> hash: the languages (up to 6), the entrypoints worth reading first (up to 8 docs, manifests and
build/test config), a suggested Docker profile, and whether the evidence is clear. Vendored and generated folders are
skipped, file contents are never read, and nothing touches the database."""
import unittest

from hubstore.context_index import EXT_LANGUAGE, PROFILES, ROOT_MARKERS, summarize

__all__ = ['ContextIndexTests']

def files(*paths):
 """A manifest of the given paths: the hash values are never read, so any value stands in."""
 return {path: 'h%d' % i for i, path in enumerate(paths)}

def many(extension, count, folder='src'):
 return {f'{folder}/{i}.{extension}': 'h' for i in range(count)}

class ContextIndexTests(unittest.TestCase):
 def test_runtime_recommendations(self):
  from hubstore.context_index import environment_plan
  node=environment_plan(files('package.json','package-lock.json','next.config.ts','test/x.test.js','vendor/foo/manage.py','compose.yaml'))
  self.assertEqual((node['profile'],node['check'],node['tools'],node['compose']),('node','node',['Next.js'],True))
  self.assertEqual(node['manifests'],['package.json','package-lock.json'])
  self.assertEqual(environment_plan(files('go.mod','lib_test.go'))['check'],'go')
  self.assertEqual(environment_plan(files('manage.py','tests/test_api.py'))['check'],'python')
  self.assertFalse(environment_plan(files('requirements.txt','package.json'))['profile'])
  self.assertFalse(environment_plan(files('package.json','node_modules/app/f.test.js'))['check'])

 def test_the_shape_of_the_answer(self):
  got = summarize(files('README.md', 'requirements.txt', 'app.py', 'tests/test_app.py'))
  self.assertEqual(sorted(got), ['confidence', 'entrypoints', 'languages', 'suggested_profile'])
  self.assertIsInstance(got['languages'], list); self.assertIsInstance(got['entrypoints'], list)
  self.assertIn(got['suggested_profile'], (*PROFILES, 'base')); self.assertIsInstance(got['confidence'], bool)

 def test_languages_ranked_by_prevalence_and_capped_at_six(self):
  manifest = {'src/%d.py' % i: 'h' for i in range(4)}
  manifest.update(many('js', 2)); manifest.update(many('rs', 1))
  manifest.update(many('rb', 1)); manifest.update(many('php', 1)); manifest.update(many('java', 1))
  manifest.update(many('go', 1)); manifest.update(many('cpp', 1))
  got = summarize(manifest)
  self.assertEqual(got['languages'], ['python', 'javascript', 'c++', 'go', 'java', 'php'])  # the last two tie alphabetically
  self.assertLessEqual(len(got['languages']), 6)

 def test_entrypoints_docs_first_then_manifests_and_build_config_capped_at_eight(self):
  manifest = {'app.py': 'h', 'notes/design.md': 'h'}
  manifest.update(files('package.json', 'Dockerfile', 'LICENSE', 'CONTRIBUTING.md', 'go.mod', 'Makefile',
   '.github/workflows/test.yml', 'AI_CONTEXT.md', 'CHANGELOG.md', 'README.md'))
  got = summarize(manifest)
  self.assertEqual(got['entrypoints'][:3], ['README.md', 'AI_CONTEXT.md', 'CONTRIBUTING.md'])
  for name in ('package.json', 'go.mod', 'Dockerfile', '.github/workflows/test.yml'):
   self.assertIn(name, got['entrypoints'])
  self.assertNotIn('CHANGELOG.md', got['entrypoints'])  # past the 8-entry cap
  self.assertLessEqual(len(got['entrypoints']), 8)

 def test_a_root_manifest_settles_the_profile(self):
  for marker, profile in (('requirements.txt', 'python'), ('package.json', 'node'), ('go.mod', 'go'), ('pom.xml', 'java')):
   got = summarize(files(marker, 'src/thing.txt'))
   self.assertEqual(got['suggested_profile'], profile, marker)
   self.assertTrue(got['confidence'], marker)

 def test_code_files_settle_it_without_a_manifest(self):
  for ext, profile in (('py', 'python'), ('ts', 'node'), ('go', 'go'), ('java', 'java')):
   got = summarize(many(ext, 2))
   self.assertEqual(got['suggested_profile'], profile, ext)
   self.assertTrue(got['confidence'], ext)

 def test_no_evidence_answers_base_without_confidence(self):
  got = summarize(files('essay.md', 'picture.png'))
  self.assertEqual(got['suggested_profile'], 'base')
  self.assertFalse(got['confidence'])
  self.assertEqual(summarize({})['suggested_profile'], 'base')

 def test_a_tie_is_not_confident(self):
  got = summarize(files('a.py', 'b.js', 'README.md'))
  self.assertIn(got['suggested_profile'], ('python', 'node'))
  self.assertFalse(got['confidence'])

 def test_vendored_and_generated_folders_are_ignored(self):
  got = summarize({'package.json': 'h', 'src/app.py': 'h', 'src/app.js': 'h',
   'node_modules/bignumber.js/lib.js': 'h', 'vendor/web.go': 'h', 'dist/bundle.js': 'h',
   'site-packages/django.py': 'h', 'target/Main.java': 'h', 'build/gen.py': 'h', '.venv/tool.py': 'h'})
  self.assertEqual(got['suggested_profile'], 'node')  # package.json resolves a tie between source languages
  self.assertTrue(got['confidence'])
  self.assertEqual(got['entrypoints'], ['package.json'])  # a lone root manifest is still an entrypoint
  self.assertEqual(got['languages'], ['javascript', 'json', 'python'])  # only the project's own files count

 def test_empty_and_bad_manifests(self):
  self.assertEqual(summarize({}), {'languages': [], 'entrypoints': [], 'suggested_profile': 'base', 'confidence': False})
  for bad in (None, [], 'a.py', 5, {'a.py': 'h', 3: 'h'}):
   with self.assertRaises(ValueError, msg=repr(bad)):
    summarize(bad)

 def test_the_only_entrypoint_of_a_plain_repo_is_its_readme(self):
  self.assertEqual(summarize(files('README.md', 'main.py'))['entrypoints'], ['README.md'])

 def test_the_table_shapes(self):
  self.assertIsInstance(EXT_LANGUAGE, dict); self.assertIsInstance(ROOT_MARKERS, dict)
  self.assertEqual(PROFILES, ('python', 'node', 'java', 'go'))

if __name__ == '__main__':
 unittest.main()
