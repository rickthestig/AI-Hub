"""Low-usage status line and guard lifecycle, using isolated files only."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import modelswitch as m


class LowUsageTests(unittest.TestCase):
    def test_flag_guard_and_settlement_lifecycle(self):
        def call(fn, payload):
            out = io.StringIO()
            with patch.object(sys, 'stdin', io.StringIO(json.dumps(payload))), contextlib.redirect_stdout(out):
                fn(SimpleNamespace(event=''))
            return out.getvalue()

        with tempfile.TemporaryDirectory() as temp, \
             patch.object(m, 'LOW_DIR', Path(temp) / 'low'), \
             patch.object(m, 'report_usage_left', return_value=False), \
             patch.object(m, 'load_config', return_value={'low_percent': 5, 'watch': ['five_hour']}):
            payload = {'session_id': 'test-session', 'cwd': temp,
                       'rate_limits': {'five_hour': {'used_percentage': 40, 'resets_at': 2000000000}}}
            self.assertIn('5h 60% left', call(m.cmd_statusline, payload))
            self.assertFalse(list(m.LOW_DIR.glob('*.json')))
            payload['rate_limits']['five_hour']['used_percentage'] = 96
            self.assertIn('HANDOFF ARMED', call(m.cmd_statusline, payload))
            flag_path = next(m.LOW_DIR.glob('*.json'))
            hook = {'session_id': 'test-session', 'hook_event_name': 'PostToolUse'}
            self.assertEqual(call(m.cmd_guard, {**hook, 'session_id': 'other'}), '')
            self.assertIn('additionalContext', json.loads(call(m.cmd_guard, hook))['hookSpecificOutput'])
            self.assertEqual(call(m.cmd_guard, hook), '')
            flag = m.aihub.load(flag_path); flag['last_attempt'] = 0; m.aihub.save(flag_path, flag)
            stop = {**hook, 'hook_event_name': 'Stop'}
            self.assertEqual(call(m.cmd_guard, {**stop, 'stop_hook_active': True}), '')
            self.assertEqual(json.loads(call(m.cmd_guard, stop))['decision'], 'block')
            m.settle_low_flags(temp)
            self.assertEqual(m.aihub.load(flag_path)['state'], 'done')
            self.assertEqual(call(m.cmd_guard, hook), '')
            self.assertNotIn('HANDOFF ARMED', call(m.cmd_statusline, payload))


if __name__ == '__main__':
    unittest.main()
