"""What the portal shows is what the hub holds now (hub 1.231.0): late answers stay with their own project, a project's Settings never keep
the switches of the project before, lists say when they stop and go on when asked, redraws keep what you typed and where you were, and role
and access menus ask. The node tests do the page's part (portal_tests/*_test.js, listed below); the store tests cover the paged history and
the order of the quick tasks."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import os, shutil as _shutil, subprocess, unittest
from pathlib import Path
__all__=['PortalDataPageTests','HistoryPageTests','QuickTaskOrderTests']
ROOT=Path(__file__).resolve().parents[1]


@unittest.skipUnless(_shutil.which('node'), 'node is not installed')
class PortalDataPageTests(unittest.TestCase):
    def node(self, name):
        r = subprocess.run(['node', str(ROOT / 'portal_tests' / name)], capture_output=True, text=True, timeout=180)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr); return r.stdout

    def test_late_answers_and_old_switches_stay_with_their_project(self):
        self.assertIn('project race: ok', self.node('project_race_test.js'))

    def test_home_catch_up_stays_open(self):
        self.assertIn('catch up stays: ok', self.node('catch_up_stay_test.js'))

    def test_the_task_panel_ends_on_the_card_pressed_last(self):
        self.assertIn('task panel, last pressed wins: ok', self.node('task_panel_last_test.js'))

    def test_the_board_redraw_keeps_what_did_not_change(self):
        self.assertIn('board redraw: ok', self.node('board_redraw_test.js'))

    def test_history_goes_back_to_the_first_revision(self):
        self.assertIn('history pages: ok', self.node('history_pages_test.js'))

    def test_a_save_in_parts_and_many_notes_are_one_line(self):
        self.assertIn('parts and notes: ok', self.node('parts_and_notes_test.js'))

    def test_lessons_keep_the_words_you_typed(self):
        self.assertIn('lessons keep edits: ok', self.node('lessons_keep_test.js'))

    def test_role_and_access_menus_ask_and_go_back(self):
        self.assertIn('role menus: ok', self.node('role_menus_test.js'))

    def test_lists_say_when_they_stop(self):
        self.assertIn('list ends: ok', self.node('list_ends_test.js'))

    def test_projects_filter_and_skills_by_the_page(self):
        self.assertIn('long lists: ok', self.node('long_lists_test.js'))


class HistoryPageTests(unittest.TestCase):
    """project_history (hub 1.231.0): before it, nobody could list more than a project's newest 500 revisions."""
    def test_every_revision_can_be_listed_kept_and_pruned_in_one_order(self):
        t = tag(); p = store.create_project('Pages ' + t)['id']
        for i in range(1, 13): save(p, {'a.txt': str(i)}, 'save %d' % i, prompt='long prompt ' * 50, model='m')
        with store.connect() as c:   # thinned here and there, as retention leaves a project
            for r in (2, 3, 5, 8):
                c.execute('INSERT INTO pruned VALUES(?,?,?,?,?,?)', (p, r, 1.0, 'save %d' % r, 'm', '')); c.execute('DELETE FROM checkpoints WHERE project=? AND revision=?', (p, r))
        seen, before = [], 0
        for _ in range(9):
            got = store.project_history(p, before, 5); seen += got['history']
            self.assertEqual((got['history_total'], got['pruned_total']), (8, 4))
            if not got['more']: break
            before = got['history'][-1]['revision']
        self.assertEqual([h['revision'] for h in seen], list(range(12, 0, -1)))
        self.assertEqual([h['revision'] for h in seen if h.get('pruned')], [8, 5, 3, 2])
        listed = {h['revision']: h for h in store.get_project(p, history_limit=100)['history']}
        self.assertEqual({h['revision']: h for h in seen}, listed)   # the same rows get_project gives, without files or the long prompts
        self.assertEqual(set(got), {'project', 'history', 'more', 'history_total', 'pruned_total'}); self.assertNotIn('long prompt', json.dumps(seen))
        self.assertEqual(store.project_history(p, 1), dict(project=p, history=[], more=False, history_total=8, pruned_total=4))
        self.assertEqual(store.project_history(p, 10**19)['history'], store.project_history(p)['history'])   # beyond any database's whole numbers
        self.assertEqual(len(store.project_history(p, 0, 0)['history']), 1)   # at least one, as get_project
        for bad in (dict(before='3'), dict(before=True), dict(limit=1.5)):
            with self.subTest(bad), self.assertRaisesRegex(ValueError, 'whole number'): store.project_history(p, **bad)
        with self.assertRaisesRegex(ValueError, 'Project not found'): store.project_history('nope')

    def test_it_is_a_read_of_the_portal_and_no_new_right_of_a_key(self):
        from hubstore.access import READ_OPS
        from hubstore.admins import admin_may
        from hubweb.operations import ADMIN, OPS, UNAUDITED
        self.assertIn('project_history', ADMIN); self.assertNotIn('project_history', OPS)
        self.assertIn('project_history', READ_OPS); self.assertIn('project_history', UNAUDITED)
        for role in ('security', 'people', 'auditor'): self.assertFalse(admin_may(role, 'project_history'), role)   # as get_project: they do not open projects


class QuickTaskOrderTests(unittest.TestCase):
    """Board runs are kept in the quick tasks' table: twenty newer finished ones pushed a task that still waited off the list (hub 1.231.0)."""
    def test_a_waiting_task_stays_on_the_list_when_asked_for_first(self):
        t = tag(); to = store.tokens_create('Desk ' + t)['id']
        old = store.prompt_handoff_create('web', 'still waits ' + t, to)['id']; made = []
        self.addCleanup(lambda: store.tokens_revoke(to))
        for i in range(25):
            x = store.prompt_handoff_create('web', f'newer {i} {t}', to)['id']; store.prompt_handoff_cancel(x); made.append(x)
        self.addCleanup(lambda: store.prompt_handoff_cancel(old))
        self.assertNotIn(old, [r['id'] for r in store.prompt_handoffs_list(20)])   # as before: newest first, whatever its state (other tests' rows may be among them)
        mine = [r['id'] for r in store.prompt_handoffs_list(200) if r['id'] in made + [old]]; self.assertEqual(mine, (made[::-1] + [old])[:len(mine)])
        rows = store.prompt_handoffs_list(200, waiting_first=True); at = [r['status'] in ('pending', 'claimed') for r in rows]
        self.assertEqual(at, sorted(at, reverse=True)); self.assertIn(old, [r['id'] for r in rows if r['status'] == 'pending'])
        done = [r['id'] for r in rows if r['id'] in made]; self.assertEqual(done, made[::-1][:len(done)])   # the finished ones keep newest first
        from hubweb import operations
        self.assertIn(old, [r['id'] for r in operations.ADMIN['prompt_handoffs_list'](200, waiting_first=True)])
