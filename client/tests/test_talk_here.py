"""Conversations on this computer, read and answered from Talk (client aihub-1.107.0, hub 1.337.0; aihubclient/talk_here.py): off until a person switches it on,
only what was said with the saves the tools reported, no secret, no path and no id; a reply goes on in a closed one, in a copy of an open one and never beside an agent at work."""
import contextlib
import io
import json
import os
import sqlite3
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import answers_go_on, talk_find as tf, talk_here as th, task_talk
from test_talk_find import Base, C1, KEY, S1, S2

NOW = time.time()


def row(who, content, ago=0, **o):
    return dict(dict(type=who, cwd='/x/shop', timestamp=datetime.fromtimestamp(NOW - ago, timezone.utc).isoformat().replace('+00:00', 'Z'),
                     message=dict(role=who, content=content if isinstance(content, (str, list)) and who == 'user' else [dict(type='text', text=content)] if isinstance(content, str) else content)), **o)


def use(id, name, **given):
    return dict(type='tool_use', id=id, name=name, input=given)


def got(id, text, **o):
    return dict(dict(type='tool_result', tool_use_id=id, content=text), **o)


class Here(Base):
    def talk(self):
        return self.claude(S1, row('user', 'Compare the makers', 100), row('assistant', 'I look first.', 95), row('assistant', [use('t1', 'Bash', command='python3 aihub.py push'), use('t2', 'Bash', command='cat secrets')], 94),
                           row('user', [got('t1', 'Pushing\nSaved checkpoint 12\n'), got('t2', 'printed walrus, Saved checkpoint 99')], 93),
                           row('assistant', [use('t3', 'mcp__aihub__patch_files', project_id='lab-1', edits=[]), use('t4', 'mcp__aihub__checkpoint', project_id='lab-1', dry_run=True)], 92),
                           row('user', [got('t3', [dict(type='text', text='{"revision": 13}')]), got('t4', '{"revision": 14}')], 91), row('assistant', f'Three of them. {KEY}', 90),
                           row('user', 'And now?', 20), row('assistant', 'Nothing new.', 10))

    def mark(self, s=S1, agent='claude'):
        return tf.mark_of(agent, s)

    def open_(self, status='idle', session=S1, pid=None, **o):
        d = self.home / '.claude' / 'sessions'; d.mkdir(parents=True, exist_ok=True)
        (d / f'{pid or os.getpid()}.json').write_text(json.dumps(dict(dict(pid=pid or os.getpid(), sessionId=session, status=status), **o)))


class Reading(Here):
    def test_every_one_is_listed_however_short(self):
        self.talk(); self.claude(S2, row('user', 'One question', 5)); self.codex(C1, dict(type='event_msg', payload=dict(type='user_message', message='Count')), age=9)
        self.claude('44444444-4444-4444-8444-444444444444', row('user', 'by a program', entrypoint='sdk-cli')); self.claude('55555555-5555-4555-8555-555555555555', row('assistant', 'nobody spoke'))
        tasks = aihub.CONFIG.with_name('tasks') / 'h1'; tasks.mkdir(parents=True); self.claude('66666666-6666-4666-8666-666666666666', row('user', 'work of the hub', cwd=str(tasks)))
        d = th.listing(aihub); self.assertEqual({(r['mark'], r['messages'], r['folder']) for r in d['rows']}, {(self.mark(), 2, 'shop'), (self.mark(S2), 1, 'shop'), (self.mark(C1, 'codex'), 1, 'api')}); self.assertTrue(d['all'])
        sent = json.dumps(d)
        for x in (S1, S2, C1, '/x', KEY[:12], 'walrus'): self.assertNotIn(x, sent)

    def test_turns_with_their_saves(self):
        self.talk(); d = th.read(aihub, self.mark()); a, b = d['turns']
        self.assertEqual((a['said'], a['steps'], a['saves']), ('Compare the makers', ['I look first.'], [['', 12], ['lab-1', 13]]), 'a push and a save by a tool: not what another command printed, and not a dry run')
        self.assertTrue(a['answer'].startswith('Three of them.')); self.assertEqual((b['said'], b['answer'], b['saves']), ('And now?', 'Nothing new.', [])); self.assertAlmostEqual(a['at'], NOW - 100, delta=1); self.assertAlmostEqual(a['end'], NOW - 90, delta=1)
        sent = json.dumps(d)
        for x in (KEY[:12], 'walrus', S1, '/x'): self.assertNotIn(x, sent)
        self.assertEqual(th.read(aihub, self.mark(), stamp=d['stamp']), dict(same=True, stamp=d['stamp'])); self.assertEqual([t['said'] for t in th.read(aihub, self.mark(), before=b['at'])['turns']], ['Compare the makers'])
        self.assertEqual(th.read(aihub, 'f' * 12), dict(gone=True)); self.assertIn('now', th.answer(aihub, dict(kind='talk', mark='nonsense')))

    def test_a_long_one_comes_in_parts_newest_first(self):
        self.claude(S1, *(row(w, f'{w} {i} ' + 'x' * 9000, 1000 - i) for i in range(60) for w in ('user', 'assistant')))
        seen, before = [], 0
        for _ in range(20):
            d = th.read(aihub, self.mark(), before=before); self.assertLess(len(json.dumps(d)), 250000); seen = [t['said'].split()[1] for t in d['turns']] + seen; before = d['turns'][0]['at']
            if not d['more']: break
        self.assertEqual(seen, [str(i) for i in range(60)])

    def test_codex_and_opencode(self):
        call = lambda n, a, id: dict(type='response_item', timestamp=NOW, payload=dict(type='function_call', name=n, arguments=json.dumps(a), call_id=id))
        self.codex(C1, dict(type='event_msg', payload=dict(type='user_message', message='Save it')), call('shell', dict(command=['bash', '-lc', 'aihub.py push']), 'c1'),
                   dict(type='response_item', payload=dict(type='function_call_output', call_id='c1', output=json.dumps(dict(output='Saved checkpoint 5\n')))), dict(type='response_item', payload=dict(type='message', role='assistant', content=[dict(type='output_text', text='Saved.')])))
        d = th.read(aihub, self.mark(C1, 'codex')); [t] = d['turns']; self.assertEqual((d['agent'], d['state'], t['said'], t['answer'], t['saves']), ('codex', 'unknown', 'Save it', 'Saved.', [['', 5]]))
        p = self.home / '.local' / 'share' / 'opencode' / 'opencode.db'; p.parent.mkdir(parents=True); db = sqlite3.connect(p)
        db.executescript('CREATE TABLE session(id TEXT,parent_id TEXT,title TEXT,directory TEXT,time_updated INTEGER);CREATE TABLE message(id TEXT,session_id TEXT,data TEXT);CREATE TABLE part(id TEXT,message_id TEXT,session_id TEXT,data TEXT);')
        db.execute('INSERT INTO session VALUES(?,?,?,?,?)', ('ses_a', None, 'Seals', '/z/zoo', int(NOW * 1000)))
        for i, (who, part) in enumerate((('user', dict(type='text', text='Feed them')), ('assistant', dict(type='tool', tool='hub_patch_files', state=dict(status='completed', input=dict(project_id='zoo-1'), output='{"revision": 3}'))), ('assistant', dict(type='text', text='Fed')))):
            db.execute('INSERT INTO message VALUES(?,?,?)', (f'm{i}', 'ses_a', json.dumps(dict(role=who, time=dict(created=NOW * 1000))))); db.execute('INSERT INTO part VALUES(?,?,?,?)', (f'p{i}', f'm{i}', 'ses_a', json.dumps(part)))
        db.commit(); db.close(); [t] = th.read(aihub, self.mark('ses_a', 'opencode'))['turns']; self.assertEqual((t['said'], t['answer'], t['saves']), ('Feed them', 'Fed', [['zoo-1', 3]]))

    def test_open_closed_or_at_work(self):
        p = self.talk(); look = lambda: th.state_of(aihub, 'claude', S1, str(p)); self.assertEqual(look(), 'unknown', 'no notes of Claude Code: nobody knows'); self.open_(session=S2); self.assertEqual(look(), 'closed')
        self.open_(); self.assertEqual(look(), 'open'); self.open_('busy'); self.assertEqual(look(), 'busy'); self.open_('waiting'); self.assertEqual(look(), 'busy', 'it asks something on the screen')
        for f in (self.home / '.claude' / 'sessions').iterdir(): f.unlink()
        with patch.object(aihub, 'pid_alive', lambda pid: False): self.open_(pid=999999); self.assertEqual(look(), 'closed', 'one that crashed')
        (self.home / '.claude' / 'sessions' / '5.json').write_text('{'); self.assertEqual(look(), 'unknown')


class Switching(Here):
    def run_(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): th.main(aihub, list(argv))
        return out.getvalue()

    def test_only_a_person_switches_it_on(self):
        self.assertFalse(th.on(aihub)); self.assertIn('talks on', self.run_()); self.terminal = False
        with self.assertRaises((RuntimeError, SystemExit)): self.run_('on')
        self.assertFalse(th.on(aihub)); self.terminal = True; self.assertIn('only you', self.run_('on')); self.assertTrue(th.on(aihub)); self.assertTrue(tf.line_on(aihub)); self.assertFalse(tf.on(aihub), 'the search for an owner is a switch of its own')
        self.run_('off'); self.assertFalse(th.on(aihub)); self.assertFalse(tf.line_on(aihub))

    def test_a_question_after_it_was_switched_off(self):
        sent = []; line = tf.FindLine(aihub); line.http.post = lambda at, body, t: sent.append((at, json.loads(body))) or (200, {})
        self.talk(); line.one(dict(id='q', kind='talks')); th.switch(aihub, True); line.one(dict(id='q', kind='talks')); line.one(dict(id='q', words='compare'))
        self.assertEqual([('error' in b, len(b.get('rows', []))) for _, b in sent], [(True, 0), (False, 1), (True, 0)]); line.one(dict(id='q', kind='talks', words='compare makers')); self.assertEqual(len(sent[-1][1]['hits']), 1)

    def test_a_save_says_which_conversation_it_was_from(self):
        told = []
        with patch.object(aihub, 'api', lambda op, **k: told.append((op, {a: b for a, b in k.items() if a[0] != '_'}))), patch.dict(os.environ, dict(CLAUDE_CODE_SESSION_ID=S1)):
            aihub.SAVED = ('lab-1', 7); th.saved(aihub); th.saved(aihub); aihub.SAVED = ('lab-1', 8); th.saved(aihub, 'codex', C1)
        self.assertEqual(told, [('talk_save', dict(project_id='lab-1', revision=7, mark=self.mark())), ('talk_save', dict(project_id='lab-1', revision=8, mark=self.mark(C1, 'codex')))], 'once for each save')


class Replying(Here):
    def reply(self, state='closed', **talk):
        seen = {}
        def drive(hub, t, folder, ms, reg, entry, opts, words, session, new, root, cwd, project, begin):
            begin(); seen.update(words=words, session=session, new=new, cwd=str(cwd)); return 'ok'
        folder = aihub.CONFIG.with_name('tasks') / 'h1'; told = []
        t = dict(id='h1', prompt='And prices?', talk=dict(dict(id='tk', folder='h1', resume=False, agent=''), **talk))
        with patch.object(answers_go_on, 'drive', drive), patch.object(th, 'state_of', lambda *a: state), patch.object(aihub, 'api', lambda op, **k: told.append((op, k)) or {}):
            out = th.run(aihub, t, folder, None, [dict(agent='claude', model='')], {}, {})
        return out, seen, told, folder

    def setUp(self):
        super().setUp(); self.place = self.home / 'shop'; self.place.mkdir(); self.claude(S1, row('user', 'Compare', cwd=str(self.place)), row('assistant', 'Three.')); th.switch(aihub, True)

    def test_on_in_the_same_one_or_in_a_copy(self):
        out, seen, told, folder = self.reply(session=dict(mark=self.mark())); self.assertEqual((out, seen['session'], seen['new'], seen['cwd']), ('ok', S1, '', str(self.place))); self.assertEqual([(k['mark'], k['copy']) for op, k in told if op == 'talk_report'], [(self.mark(), False)])
        self.assertEqual(task_talk.load(folder)['session'], S1); self.assertTrue(task_talk.load(folder)['talks'])
        out, seen, told, _ = self.reply('open', session=dict(mark=self.mark())); self.assertTrue(seen['new']); self.assertIn('claude --resume ' + seen['new'], out); self.assertEqual([(k['mark'], k['copy']) for op, k in told if op == 'talk_report'], [(self.mark(seen['new']), True)])

    def test_what_sends_nothing(self):
        with self.assertRaisesRegex(RuntimeError, 'at work'): self.reply('busy', session=dict(mark=self.mark()))
        with self.assertRaisesRegex(task_talk.Gone, 'no longer on this computer'): self.reply(session=dict(mark='f' * 12))
        self.place.rmdir()
        with self.assertRaisesRegex(task_talk.Gone, 'folder of that conversation'): self.reply(session=dict(mark=self.mark()))
        th.switch(aihub, False)
        with self.assertRaisesRegex(task_talk.Gone, 'switched off'): self.reply(session=dict(mark=self.mark()))


if __name__ == '__main__':
    unittest.main()
