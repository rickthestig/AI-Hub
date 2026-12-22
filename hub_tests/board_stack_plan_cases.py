"""Stopgap, hub 1.139.1 (hubstore/board.py): when the OpenCode stack's own providers run out of usage, the board no longer benches the whole
stack for an hour; the Codex or Claude Code models on the account's plan that its worker reports take the work, one engine at a time."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import time, unittest
import store
from hubstore import board
__all__ = ['BoardStackPlanTests']
FLASH, CODEX, SONNET, OPUS = 'deeprelay/deepseek-v4.1-flash', 'codex/default', 'claude/sonnet', 'claude/opus'


class BoardStackPlanTests(unittest.TestCase):
    def test_what_a_run_counts_as_out(self):
        self.assertEqual(board._stack_usage_name(CODEX), 'opencode-codex')
        self.assertEqual(board._stack_usage_name(OPUS), 'opencode-claude')
        self.assertEqual(board._stack_usage_name(FLASH), board.STACK_PROVIDERS)
        self.assertEqual(board._stack_usage_name(''), board.STACK_PROVIDERS)

    def test_nothing_changes_while_the_providers_have_usage(self):
        self.assertEqual(board._stack_offer([FLASH, CODEX], []), ([FLASH, CODEX], [], ''))

    def test_plan_models_take_over_when_the_providers_are_out(self):
        for out in (board.STACK_PROVIDERS, 'opencode'):   # 'opencode': a mark made before 1.139.1
            models, spent, plan = board._stack_offer([FLASH, CODEX, SONNET, OPUS], [out])
            self.assertEqual((models, plan), ([CODEX, SONNET, OPUS], CODEX))
            self.assertNotIn('opencode', spent)
        models, spent, plan = board._stack_offer([FLASH, CODEX, SONNET], [board.STACK_PROVIDERS, 'opencode-codex'])
        self.assertEqual((models, plan), ([SONNET], SONNET))

    def test_with_no_plan_left_the_stack_counts_as_out(self):
        for models in ([FLASH], [FLASH, CODEX]):
            _, spent, plan = board._stack_offer(models, [board.STACK_PROVIDERS, 'opencode-codex'])
            self.assertEqual(plan, ''); self.assertIn('opencode', spent)
            self.assertIn('out of usage', board._lacks(dict(agents=['opencode'], spent=spent, unattended=['opencode']), 'opencode', ''))

    def test_an_entry_on_that_stack_goes_with_the_plan_model(self):
        rx = [dict(id='k1', pc='pc-aaa', stack_model=CODEX), dict(id='k2', pc='pc-bbb', stack_model='')]
        self.assertEqual(board._with_stack_model(dict(agent='opencode', model='', target='pc-aaa'), rx)['model'], CODEX)
        self.assertEqual(board._with_stack_model(dict(agent='opencode', model='', target='pc-bbb'), rx)['model'], '')
        self.assertEqual(board._with_stack_model(dict(agent='opencode', model=SONNET, target='pc-aaa'), rx)['model'], SONNET)
        self.assertEqual(board._with_stack_model(dict(agent='claude', model='', target='pc-aaa'), rx)['model'], '')

    def test_an_out_of_usage_stack_run_marks_only_its_provider(self):
        k = store.tokens_create('stack plan ' + tag())['id']
        now = time.time()
        try:
            with store.connect() as c:
                board._empty(c, dict(target=k, agent='opencode'), 'Vibe Bridge 402: out of usage', now, FLASH)
                board._empty(c, dict(target=k, agent='opencode'), 'usage limit', now, CODEX)
                got = {r[0] for r in c.execute('SELECT agent FROM usage_reports WHERE device=?', (k,))}
                self.assertEqual(got, {board.STACK_PROVIDERS, 'opencode-codex'})
                board._empty(c, dict(target=k, agent='opencode'), 'usage limit', now)   # not in Docker: as before
                got = {r[0] for r in c.execute('SELECT agent FROM usage_reports WHERE device=?', (k,))}
                self.assertIn('opencode', got)
        finally:
            with store.connect() as c:
                c.execute('DELETE FROM usage_reports WHERE device=?', (k,))
                c.execute('DELETE FROM usage_levels WHERE target=?', (k,))
