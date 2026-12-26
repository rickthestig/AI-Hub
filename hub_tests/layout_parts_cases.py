"""The portal layout check runs its parts side by side (hub 1.303.0): what each part saw is put together, a newer pass that takes too long is
stopped and said so, and a part that must finish fails the check. No browser here: the parts are small stand-ins."""
import importlib.util, json, sys, tempfile, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load():
    spec = importlib.util.spec_from_file_location('layout_check_parts', ROOT / 'portal_tests' / 'layout_check.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


class LayoutPartsTests(unittest.TestCase):
    def setUp(self):
        self.m = load(); t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.out = Path(t.name)

    def run_parts(self, does, budget=60, names=None):
        def command(name):
            got, wait, code = does.get(name, ({}, 0, 0)); full = {'problems': [], 'arranged': [], 'tablet': {'notes': [], 'views': 0}, 'views': 1, 'seconds': 1, 'done': code == 0 and not wait, 'crashed': '', **got}
            say = 'import sys,time; open(sys.argv[1],"w").write(sys.argv[2]); time.sleep(float(sys.argv[3])); print("the end of it"); sys.exit(int(sys.argv[4]))'
            return [sys.executable, '-c', say, str(self.out / f'part-{name}.json'), json.dumps(full), str(wait), str(code)]
        return self.m.side_by_side(self.out, None, names or self.m.PARTS, budget, command)

    def test_what_the_parts_saw_comes_together(self):
        got = self.run_parts({'views-390': ({'problems': ['390px dark board: too narrow'], 'views': 7}, 0, 0), 'base': ({'tablet': {'notes': ['a note'], 'views': 9}}, 0, 0), 'find': ({'arranged': ['find: 3 s']}, 0, 0)})
        self.assertEqual(got['problems'], ['390px dark board: too narrow']); self.assertEqual(got['crashed'], ''); self.assertFalse(got['none'])
        self.assertEqual(got['views'], len(self.m.PARTS) - 1 + 7); self.assertEqual(got['tablet'], {'notes': ['a note'], 'views': 9}); self.assertIn('find: 3 s', got['arranged'])

    def test_a_newer_pass_that_takes_too_long_is_stopped_and_said_so(self):
        began = time.monotonic(); got = self.run_parts({'find': ({'arranged': ['seen so far']}, 60, 0)}, 6, ('views-390', 'find'))
        self.assertLess(time.monotonic() - began, 30); self.assertEqual(got['crashed'], ''); self.assertIn('seen so far', got['arranged'])
        self.assertTrue([a for a in got['arranged'] if a.startswith('part find was not finished after 6 s: the pass stopped')], got['arranged'])

    def test_a_part_that_must_finish_fails_the_check(self):
        got = self.run_parts({'views-1400': ({'crashed': 'Traceback: no such button'}, 0, 1), 'files': ({}, 0, 1)})
        self.assertIn('part views-1400 ended with 1\nTraceback: no such button', got['crashed']); self.assertNotIn('files', got['crashed'])
        self.assertTrue([a for a in got['arranged'] if a.startswith('part files ended with 1: the pass stopped.') and 'the end of it' in a])
        self.assertIn('part base was not finished', self.run_parts({'base': ({}, 60, 0)}, 3, ('base',))['crashed'])

    def test_no_browser_is_not_a_failure(self):
        got = self.run_parts({'views-2560': ({}, 0, 2)}); self.assertTrue(got['none'])

    def test_every_pass_belongs_to_a_part(self):
        text = (ROOT / 'portal_tests' / 'layout_check.py').read_text(encoding='utf-8'); import re
        named = {n for part in self.m.PARTS for n, _ in self.m.passes(part, None, '', self.out, [], None)}; self.assertGreater(len(named), 14)
        table = text[text.index('def passes('):text.index('def run(')]
        for d in re.findall(r'^def (\w+_pass)\(', text, re.M): self.assertIn(d + '(', table)
        self.assertLess(self.m.BUDGET, 880)
