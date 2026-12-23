"""Hub 1.241.0: taking secrets out of text (hubstore/redact.py) stays quick whatever the text is. It runs on text from outside too (a tracker's
issue, a log), and Python's patterns hold every other thread while they run."""
import time, unittest
from hubstore.redact import MARK, redact

class RedactSpeedTests(unittest.TestCase):
 def test_no_text_makes_it_slow(self):
  for part in ('a-','a.','a_','token-','token ','password.','eyJaaaaaaaaaa-','eyJaaaaaaaaaa.','SG.aaaaaaaaaaaaaaaaaa-','http','x://','a:','bearer ','authorization ','-----BEGIN ','sk-','\n',' ','ab+','://a:'):
   text=(part*(200_000//len(part)+1))[:200_000]; t=time.monotonic(); redact(text); self.assertLess(time.monotonic()-t,6,part)
 def test_what_it_takes_out_is_the_same(self):
  long='x'*300
  for text,want in (('MY_APP.db-password = hunter22','MY_APP.db-password = '+MARK),('api_key: "abcd1234"','api_key: "'+MARK+'"'),('client-secret-old=abcdefg;','client-secret-old='+MARK+';'),
   (long+'_token=abcdefg',long+'_token='+MARK),('see https://eg:hunter2@host/x','see https://'+MARK+'@host/x'),('git+ssh://eg:hunter2@host','git+ssh://'+MARK+'@host'),('nothing to hide: 5','nothing to hide: 5'),
   ('t eyJ'+'a'*40+'.eyJ'+'b'*400+'.'+'c'*43,'t '+MARK)): self.assertEqual(redact(text),want)
