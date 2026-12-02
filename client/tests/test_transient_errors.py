"""Which hub answers the client retries. Cloudflare answers 520-524 itself when it cannot reach or hear back from the hub (524 after 100 s):
one of those during a long upload in parts must cost a retry of that part, not the whole push. No network."""
import contextlib
import io
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


def http_error(code):
    return urllib.error.HTTPError('https://hub.test/ai/remote/rpc', code, 'error', {}, io.BytesIO(b'{"error": "status %d"}' % code))


class TransientTests(unittest.TestCase):
    def test_gateway_and_cloudflare_answers_are_retried_and_hub_errors_are_not(self):
        for code in (408, 429, 502, 503, 504, 520, 521, 522, 523, 524):
            with self.subTest(code=code):
                self.assertIsInstance(aihub._fail(http_error(code)), aihub.TransientError)
        for code in (400, 401, 403, 404, 409, 413, 500, 525, 526):
            with self.subTest(code=code):
                error = aihub._fail(http_error(code))
                self.assertIsInstance(error, RuntimeError); self.assertNotIsInstance(error, aihub.TransientError)

    def test_one_cloudflare_timeout_costs_one_retry(self):
        answers = [aihub._fail(http_error(524)), {'ok': True}]
        def call():
            answer = answers.pop(0)
            if isinstance(answer, Exception): raise answer
            return answer
        with patch.object(aihub, 'RETRY_DELAYS', (0, 0, 0)), contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(aihub._retrying(call, 'upload big.bin part 6/35'), {'ok': True})
        self.assertEqual(answers, [])


if __name__ == '__main__':
    unittest.main()
