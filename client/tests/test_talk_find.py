"""Finding an old conversation (client aihub-1.99.0, hub 1.280.0; aihubclient/talk_find.py): only what was said, all words in one conversation, one cleaned line, a
budget that holds, and nothing for the portal before a person switched it on here."""
import contextlib
import io
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import answers, preview_line, secrets_local, talk_find as tf

S1, S2, C1 = '11111111-1111-4111-8111-111111111111', '22222222-2222-4222-8222-222222222222', '33333333-3333-4333-8333-333333333333'
KEY = 'ghp_' + 'a1B2c3D4' * 5


def said(who, text, **o):
    return dict(dict(type=who, cwd='/x/shop', message=dict(role=who, content=text if who == 'user' else [dict(type='text', text=text)])), **o)


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.home = Path(t.name).resolve() / 'home'; conf = self.home / '.config' / 'ai-hub'; conf.mkdir(parents=True)
        self.logged, self.terminal = [], True
        for name, value in (('CONFIG', conf / 'config.json'), ('AGENT_CONFIG', conf / 'agent.json'), ('log', self.logged.append)):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        aihub.save(aihub.CONFIG, dict(url='https://hub.test', token='aih_x'))
        for p in (patch.object(Path, 'home', lambda: self.home), patch.dict(os.environ), patch.object(answers, '_terminal', lambda: self.terminal)):
            p.start(); self.addCleanup(p.stop)
        for k in (*answers.INSIDE, 'CLAUDE_CONFIG_DIR', 'CODEX_HOME', 'XDG_DATA_HOME'):
            os.environ.pop(k, None)

    def claude(self, session, *rows, folder='-x-shop', age=0, end='\n', ascii=False):
        p = self.home / '.claude' / 'projects' / folder / (session + '.jsonl'); p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('\n'.join(r if isinstance(r, str) else json.dumps(r, ensure_ascii=ascii) for r in rows) + end, encoding='utf-8')
        os.utime(p, (time.time() - age,) * 2)
        return p

    def codex(self, session, *rows, age=0):
        p = self.home / '.codex' / 'sessions' / '2026' / '12' / '01' / f'rollout-2026-12-01T10-00-00-{session}.jsonl'; p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('\n'.join(json.dumps(r) for r in (dict(type='session_meta', payload=dict(id=session, cwd='/y/api')), *rows)), encoding='utf-8'); os.utime(p, (time.time() - age,) * 2)
        return p

    def find(self, text, **o):
        return tf.search(aihub, text, **o)


class Search(Base):
    def test_what_was_said_and_nothing_else(self):
        self.claude(S1, dict(type='summary', summary='Checkout'), said('user', '<system-reminder>magic zebra</system-reminder>Fix the Café login for Zoë'), said('assistant', 'The cookie was wrong.'), said('user', [dict(type='tool_result', content='zebra printed')]),
                    said('assistant', 'side zebra', isSidechain=True), said('user', 'zebra meta', isMeta=True), said('user', 'thanks'))
        got = self.find('CAFE zoe COOKIE'); [h] = got['hits']
        self.assertEqual((h['agent'], h['folder'], h['title'], h['messages'], h['line'], h['hid'], got['all'], got['looked']), ('claude', 'shop', 'Checkout', 2, 'Fix the Café login for Zoë', False, True, 1))
        self.assertNotIn(S1, json.dumps(got)); self.assertNotIn('/x', json.dumps(got)); self.assertEqual(self.find('zebra')['hits'], []); self.assertEqual(self.find('cafe giraffe')['hits'], [], 'all of them')
        for bad in ('', ' ', 'a', ' '.join(f'w{i}' for i in range(20))):
            with self.assertRaises(RuntimeError): self.find(bad)

    def test_letters_of_every_kind(self):
        self.claude(S1, said('user', 'Łódź Malmø Ærø Świnka Straße ПРИВЕТ e' + chr(0x301) + 'tude ' + chr(0xff21) + 'BC 100%'), ascii=False); self.claude(S2, said('user', 'Déjà Ősz'), ascii=True)
        for w in ('lodz', 'malmo', 'aero', 'swinka', 'STRASSE', 'привет', 'étude', 'abc', '100%'):
            self.assertEqual([h['mark'] for h in self.find(w)['hits']], [tf.mark_of('claude', S1)], w)
        for w in ('deja', 'osz', 'Déjà ősz'): self.assertEqual([h['mark'] for h in self.find(w)['hits']], [tf.mark_of('claude', S2)], w)
        self.assertEqual(self.find('.*')['hits'], [], 'no patterns')

    def test_codex_once_and_opencode(self):
        said_ = lambda who, t: dict(type='response_item', payload=dict(type='message', role=who, content=[dict(type='input_text', text=t)]))
        self.codex(C1, said_('user', '<environment_context>walrus</environment_context>'), said_('user', 'Rename the walrus table'), dict(type='event_msg', payload=dict(type='user_message', message='Rename the walrus table')), said_('assistant', 'Done, the walrus is a seal.'), dict(type='response_item', payload=dict(type='function_call_output', output='otter')))
        [h] = self.find('walrus rename')['hits']; self.assertEqual((h['agent'], h['folder'], h['messages'], h['title']), ('codex', 'api', 1, 'Rename the walrus table')); self.assertEqual(self.find('otter')['hits'], [])
        db = sqlite3.connect(self.db()); db.executescript('CREATE TABLE session(id TEXT,parent_id TEXT,title TEXT,directory TEXT,time_updated INTEGER);CREATE TABLE message(id TEXT,session_id TEXT,data TEXT);CREATE TABLE part(id TEXT,message_id TEXT,session_id TEXT,data TEXT)')
        db.executemany('INSERT INTO session VALUES(?,?,?,?,?)', [('ses_a', None, 'Seals', '/z/zoo', int(time.time() * 1000)), ('ses_b', 'ses_a', 'child', '/z/zoo', 5)])
        for i, (s, who, text) in enumerate((('ses_a', 'user', 'Feed the walrus'), ('ses_a', 'assistant', 'Fed, with fish'), ('ses_b', 'user', 'walrus fish child'))):
            db.execute('INSERT INTO message VALUES(?,?,?)', (f'm{i}', s, json.dumps(dict(role=who)))); db.execute('INSERT INTO part VALUES(?,?,?,?)', (f'p{i}', f'm{i}', s, json.dumps(dict(type='text', text=text))))
        db.commit(); db.close()
        [h] = self.find('walrus fish')['hits']; self.assertEqual((h['agent'], h['title'], h['folder'], h['messages']), ('opencode', 'Seals', 'zoo', 1)); self.assertEqual(len(self.find('walrus')['hits']), 2)
        self.db().write_bytes(b'not a database'); self.assertEqual(len(self.find('walrus')['hits']), 1, 'one that cannot be read is passed over')

    def db(self):
        p = self.home / '.local' / 'share' / 'opencode' / 'opencode.db'; p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def test_opencode_before_its_database(self):
        base = self.home / '.local/share/opencode/storage'
        for n, d in (('session/p/ses_q.json', dict(id='ses_q', title='Old', directory='/z/zoo')), ('message/ses_q/msg_1.json', dict(role='user')), ('part/msg_1/prt_1.json', dict(type='text', text='the old walrus'))):
            f = base / n; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(json.dumps(d))
        self.assertEqual([h['title'] for h in self.find('walrus old')['hits']], ['Old'])

    def test_the_best_first(self):
        self.claude(S1, said('user', 'deploy ' + 'x ' * 3000 + 'nginx'), age=5); self.claude(S2, said('user', 'deploy nginx now'), age=90 * 86400); self.codex(C1, dict(type='event_msg', payload=dict(type='user_message', message='deploy')), dict(type='response_item', payload=dict(type='message', role='assistant', content=[dict(type='output_text', text='nginx')])), age=90 * 86400)
        self.assertEqual([h['mark'] for h in self.find('nginx deploy')['hits']], [tf.mark_of('claude', S2), tf.mark_of('claude', S1), tf.mark_of('codex', C1)])

    def test_a_secret_beside_the_words(self):
        with patch.object(secrets_local, '_keyring_set', lambda n, v: None), patch.object(secrets_local, '_keyring_get', lambda n: 'my own kept value'):
            secrets_local.set_secret(aihub, 'MINE', 'my own kept value', all_projects=True)
            for text in (f'walrus token {KEY} end', f'walrus uses my own kept value here', 'walrus ' + 'Zq8vN3tLw5Rk2Xp9Hs4JbSEEDED1' + ' end', 'walrus password=hunter2hunter2', 'y ' * 40 + 'walrus ' + 'z ' * 40 + KEY, 'walrus ' + 'q' * 1480 + ' ' + KEY[:30] + ' ' + KEY):
                self.claude(S1, said('user', text)); [h] = self.find('walrus')['hits']; sent = json.dumps(h)
                for x in (KEY[:12], 'kept value', 'SEEDED', 'hunter2'): self.assertNotIn(x, sent, text)
                self.assertLessEqual(len(h['line']), tf.LINE); self.assertIn('walrus', h['line'])
                if 'z ' not in text and 'qqq' not in text: self.assertTrue(h['hid'], text)
            self.claude(S1, said('user', f'before {KEY} after')); [h] = self.find(KEY[:10])['hits']; self.assertNotIn(KEY[:8], json.dumps(h)); self.assertTrue(h['hid'])
            for n in range(100, 200):   # wherever the cut falls
                self.claude(S1, said('user', 'walrus ' + 'ab ' * (n // 3) + 'k' * (n % 3) + ' ' + KEY + ' tail')); self.assertNotIn('ghp_', json.dumps(self.find('walrus')))

    def test_a_title_holds_no_half_of_a_secret(self):
        for room in range(370, 392):   # the first message is not cut in the middle of a key
            self.claude(S1, said('user', 'walrus' + ' ' * room + KEY + ' end')); self.assertNotIn('ghp_', json.dumps(self.find('walrus')), room)

    def test_a_file_being_written_and_broken_ones(self):
        self.claude(S1, said('user', 'the walrus'), '{"type":"user","mess', 'not json walrus', '[1]', '{"type":"user","message":{"content":[5,{"type":"text"}]}}', json.dumps(said('user', 'half of walrus'))[:-9], end='')
        self.assertEqual(self.find('walrus the')['hits'][0]['messages'], 1); self.claude(S2, '', '\x00\x00'); (self.home / '.claude/projects/-x-shop' / (C1 + '.jsonl')).write_bytes(b'\xff\xfewalrus'); self.assertEqual(len(self.find('walrus')['hits']), 1)

    def test_a_giant_one_in_bounded_memory(self):
        p = self.claude(S1, said('user', 'first walrus'))
        with open(p, 'r+b') as f:   # 200 MB that take no room on the disk
            f.seek(0, 2); f.write(b'{"type":"x","y":"'); f.seek(200 << 20); f.write(b'"}\n' + json.dumps(said('user', 'last giraffe')).encode() + b'\n')
        import tracemalloc
        tracemalloc.start(); got = self.find('giraffe', budget=60); peak = tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
        self.assertEqual([(h['folder'], h['part'], h['line']) for h in got['hits']], [('shop', True, 'last giraffe')]); self.assertLess(peak, 60 << 20)

    def test_the_time_is_up(self):
        for i in range(30): self.claude(f'{i:08d}-0000-4000-8000-000000000000', said('user', f'walrus {i}'), age=i * 86400)
        clock = [0.0]; real = tf._read_file
        def slow(*a): clock[0] += 1; return real(*a)
        with patch.object(tf, '_read_file', slow), patch.object(tf.time, 'monotonic', lambda: clock[0]): got = self.find('walrus', budget=8)
        self.assertFalse(got['all']); self.assertEqual(len(got['hits']), 8); self.assertAlmostEqual(got['back'], time.time() - 8 * 86400, delta=100)
        self.assertEqual(len(self.find('walrus')['hits']), tf.HITS, 'no more than that goes back')

    def test_five_thousand(self):
        pad = 'word ' * 800
        for i in range(5000): self.claude(f'{i:08d}-0000-4000-8000-000000000000', said('user', pad), said('assistant', 'walrus' if i == 4999 else pad), folder=f'-p{i % 50}', age=i)
        began = time.monotonic(); got = self.find('walrus', budget=60); took = time.monotonic() - began
        self.assertTrue(got['all']); self.assertEqual((got['looked'], len(got['hits'])), (5000, 1)); self.assertLess(took, 40)

    def test_work_from_the_hub_is_told_apart(self):
        d = self.home / '.config/ai-hub/tasks/ph_0123'; d.mkdir(parents=True); self.claude(S1, said('user', 'walrus', cwd=str(d))); [h] = self.find('walrus')['hits']; self.assertEqual((h['task'], h['folder']), ('ph_0123', ''))


class Command(Base):
    def run_(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): tf.main(aihub, list(argv))
        return out.getvalue()

    def test_here_without_any_switch_and_on_again(self):
        self.claude(S1, said('user', 'The walrus \x1b[31mred', cwd=str(self.home))); out = self.run_('the', 'walrus'); self.assertNotIn('\x1b', out); mark = tf.mark_of('claude', S1); self.assertIn('aihub.py find open ' + mark, out); self.assertIn('No conversation here', self.run_('giraffe'))
        gone = []
        with patch.object(modelswitch, 'agent_bin', lambda spec: '/bin/claude'), patch.object(os, 'chdir', gone.append), patch.object(os, 'execv', lambda p, a: gone.append(a)), patch.object(modelswitch, 'load_config', lambda: {}):
            if os.name != 'nt': self.run_('open', mark); self.assertEqual(gone, [str(self.home), ['/bin/claude', '--resume', S1]])
            with self.assertRaisesRegex(RuntimeError, 'not on this computer'): self.run_('open', '0' * 12)
            self.claude(S1, said('user', 'x', cwd='/no/such/folder'))
            with self.assertRaisesRegex(RuntimeError, 'folder is no longer'): self.run_('open', mark)

    def test_a_folder_with_an_odd_name(self):
        if os.name == 'nt': self.skipTest('no such names')
        d = self.home / 'a\x1b[2Jb'; d.mkdir(); self.claude(S1, said('user', 'walrus', cwd=str(d)))
        with patch.object(modelswitch, 'agent_bin', lambda spec: '/bin/claude'), patch.object(os, 'chdir', lambda p: None), patch.object(os, 'execv', lambda p, a: None), patch.object(modelswitch, 'load_config', lambda: {}):
            self.assertNotIn('\x1b', self.run_('open', tf.mark_of('claude', S1)))

    def test_only_a_person_switches_it_on(self):
        self.assertFalse(tf.on(aihub)); self.terminal = False
        with self.assertRaisesRegex(RuntimeError, 'terminal'): self.run_('on')
        self.terminal = True; os.environ['CLAUDECODE'] = '1'
        with self.assertRaisesRegex(RuntimeError, 'An agent'): self.run_('on')
        os.environ.pop('CLAUDECODE'); self.run_('on'); self.assertTrue(tf.on(aihub)); self.assertIn('is on', self.run_('status')); self.terminal = False; self.run_('off'); self.assertFalse(tf.on(aihub)); self.assertEqual(aihub.load(aihub.AGENT_CONFIG), {'projects': {}})
        self.claude(S1, said('user', 'switch it on')); self.assertIn('switch it on', self.run_('--', 'on'))


class Line(Base):
    """The waiting call, against a stand-in for the hub."""
    def setUp(self):
        super().setUp(); self.asks, self.sent, self.status, self.calls = [], [], 200, 0; test = self
        class Http(preview_line.Hub):
            def post(self, path, body, timeout):
                if path == 'wait':
                    test.calls += 1
                    got, test.asks = test.asks, []
                    if not got: time.sleep(0.02)
                    return test.status, dict(asks=got, again=0)
                test.sent.append((path, json.loads(body))); return 200, {}
        p = patch.object(preview_line, 'Hub', Http); p.start(); self.addCleanup(p.stop); p = patch.dict(tf.__dict__, _LINE=[None]); p.start(); self.addCleanup(p.stop); self.addCleanup(tf.switch, aihub, False)

    def until(self, f):
        end = time.monotonic() + 30
        while not f():
            self.assertLess(time.monotonic(), end); time.sleep(0.01)

    def test_nothing_before_it_is_on_and_answers_then(self):
        tf.tick(aihub); self.assertIsNone(tf._LINE[0]); self.claude(S1, said('user', 'the walrus')); tf.switch(aihub, True); tf.tick(aihub); one = tf._LINE[0]; tf.tick(aihub); self.assertIs(tf._LINE[0], one)
        self.asks = [dict(id='a/1', words='walrus'), dict(id='b', words='x'), dict(id=5), 'odd']; self.until(lambda: len(self.sent) == 2); got = dict(self.sent)
        self.assertEqual(got['answer/a%2F1']['hits'][0]['line'], 'the walrus'); self.assertIn('Give one to', got['answer/b']['error']); tf.switch(aihub, False); self.until(lambda: not one.is_alive())

    def test_switched_off_in_between(self):
        self.claude(S1, said('user', 'the walrus')); tf.switch(aihub, True); real = tf.search
        def search(*a, **k): got = real(*a, **k); tf.switch(aihub, False); return got
        with patch.object(tf, 'search', search): tf.tick(aihub); self.asks = [dict(id='a', words='walrus')]; self.until(lambda: self.sent)
        self.assertNotIn('walrus', json.dumps(self.sent)); self.assertIn('switched off', self.sent[0][1]['error'])

    def test_an_older_hub_is_left_alone(self):
        self.status = 404; line = tf.FindLine(aihub); self.assertEqual(line.once(None), 600); self.status = 502; self.assertLess(line.once(None), 61); self.assertEqual(self.logged, [])


if __name__ == '__main__':
    unittest.main()
