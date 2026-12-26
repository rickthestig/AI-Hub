"""aihub-1.98.0 (hub 1.267.0): a run that goes in circles (aihubclient/circles.py), the pause it gets and how that ends (task_live.py). The transcripts look like the
real ones; the agents are small programs that write them as Claude Code, Codex and OpenCode do; the hub is a stand-in. No network and no Docker."""
import json
import os
import re
import stat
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
from aihubclient import circles, project_worker as pw, run_cost, task_live, tasks, worker_plans
from test_prompt_handoffs import Base
from test_review_wrap import Hub as ReviewHub

ERR = 'Exit code 1\n\n> shop@1.0.0 test\n> jest\n\nFAIL src/cart.test.js\n  total\n    x adds the tax (3 ms)\n\n    TypeError: Cannot read properties of undefined (reading \'rate\')\n\n      at total (src/cart.js:{line}:19)\n\nTests: 1 failed, 11 passed, 12 total\nTime:        {t} s'


class FakeLive:
    def __init__(self, values=()):
        self.state, self.values, self.said = 'running', values, []

    def say_circle(self, what):
        self.said.append(what)


class Records(unittest.TestCase):
    """Writes a transcript a step at a time, and lets the watch look at it."""
    agent = 'claude'

    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.base = Path(d.name).resolve(); self.folder = self.base / 'work'; self.folder.mkdir()
        self.box = self.base / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', str(self.folder)); self.day = self.base / 'sessions' / '2026' / '12' / '23'
        self.now, self.i = time.time() - 4000, 0
        self.live = FakeLive()
        self.watch = circles.Watch(aihub, {'id': 'bt_1', 'circles': 'ask'}, self.live)

    def begin(self, agent=None):
        self.agent = agent or self.agent
        src = run_cost.ClaudeRun(self.base / 'projects', self.folder) if self.agent == 'claude' else run_cost.CodexRun(self.base / 'sessions', self.folder)
        cm = self.watch.during(self.agent, src, self.folder)
        with patch.object(circles, 'EVERY', 3600):
            cm.__enter__()
        self.watch.floor = 0   # the steps here are written as of an hour ago
        self.addCleanup(cm.__exit__, None, None, None)
        return self

    def write(self, rows, name='s.jsonl'):
        if self.agent == 'claude':
            p = self.box / name
        else:
            p = self.day / ('rollout-2026-12-23T10-00-00-' + name); rows = rows if p.exists() else [{'type': 'session_meta', 'payload': {'id': 'x', 'cwd': str(self.folder)}}] + rows
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open('a') as f:
            f.write(''.join(json.dumps(r) + '\n' for r in rows))

    def step(self, tool, args, said='', bad=False, name='s.jsonl', after=10, **more):
        """One tool call and its answer, `after` seconds after the one before."""
        self.i += 1; self.now += after
        at = time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(self.now)); id = f'toolu_{self.i}'
        if self.agent == 'claude':
            self.write([{'type': 'assistant', 'cwd': str(self.folder), 'timestamp': at, 'message': {'id': f'm{self.i}', 'content': [{'type': 'text', 'text': 'Let me try.'}, {'type': 'tool_use', 'id': id, 'name': tool, 'input': args}]}, **more},
                        {'type': 'user', 'cwd': str(self.folder), 'timestamp': at, 'message': {'content': [{'type': 'tool_result', 'tool_use_id': id, 'content': [{'type': 'text', 'text': said}], **({'is_error': True} if bad else {})}]}, **more}], name)
        else:
            item = lambda **p: {'type': 'response_item', 'timestamp': at, 'payload': p}
            if tool == 'apply_patch':
                self.write([item(type='custom_tool_call', name=tool, input=args['input'], call_id=id), item(type='custom_tool_call_output', call_id=id, output=said)], name)
            else:
                out = said if tool == 'write_stdin' else f'Chunk ID: {self.i:06x}\nWall time: 0.{self.i} seconds\nProcess exited with code {int(bad)}\nOriginal token count: 9\nOutput:\n{said}'
                self.write([item(type='function_call', name=tool, arguments=json.dumps(args), call_id=id), item(type='function_call_output', call_id=id, output=out)], name)

    def runs(self, n=1, command='npm test', said=ERR, bad=True, **more):
        for _ in range(n):
            text = said.format(line=40 + self.i % 3, t=round(1 + self.i / 7, 3)) if said is ERR else said
            self.step(*(('Bash', {'command': command, 'description': 'Try'}) if self.agent == 'claude' else ('exec_command', {'cmd': command, 'workdir': str(self.folder)})), text, bad, **more)

    def look(self):
        self.watch.look()
        return self.live.said[-1] if self.live.said else None

    def none(self):
        self.look(); self.assertEqual(self.live.said, [])


class SignTests(Records):
    def test_the_same_command_with_the_same_answer_first_told_then_asked(self):
        for agent in ('claude', 'codex'):
            with self.subTest(agent):
                self.setUp(); self.begin(agent); self.runs(5); self.none(); self.runs()
                self.assertEqual({k: v for k, v in self.look().items() if k != 'since'}, dict(kind='same', what='ran `npm test`', times=6, end='error', steps=1, ask=False, note=True))
                self.assertLess(abs(self.live.said[-1]['since'] - (self.now - 50)), 2)
                self.runs(2); self.assertEqual((self.look()['times'], self.look()['ask']), (8, False)); self.runs(); self.assertEqual((self.look()['times'], self.look()['ask']), (9, True))
                n = len(self.live.said); self.runs(5); self.look(); self.assertEqual(len(self.live.said), n, 'asked once')

    def test_five_more_minutes_of_the_same_are_enough(self):
        self.begin(); self.runs(6); self.look(); self.runs(after=280); self.assertFalse(self.look()['ask']); self.runs(after=30); self.assertEqual((self.look()['ask'], self.look()['times']), (True, 8))

    def test_other_steps_in_between_do_not_hide_it(self):
        self.begin()
        for i in range(6):
            self.runs(); self.step('Read', {'file_path': f'/w/src/f{i}.js'}, f'line of file {i}'); self.step('Grep', {'pattern': f'rate{i}'}, 'No matches found'); self.step('TodoWrite', {'todos': [i]}, 'ok')
        self.assertEqual((self.look()['kind'], self.look()['times']), ('same', 6))

    def test_a_button_that_fails_and_a_page_that_stays_the_same_are_signs(self):
        self.begin()
        for _ in range(6): self.step('mcp__playwright__browser_click', {'ref': 'e12'}, 'Error: element e12 is not found', True)
        self.assertEqual((self.look()['times'], self.look()['end']), (6, 'error'))
        self.setUp(); self.begin()
        for _ in range(6): self.step('mcp__playwright__browser_click', {'ref': 'e12'}, 'ok'); self.step('mcp__playwright__browser_snapshot', {}, 'button Save (disabled)')
        self.assertEqual((self.look()['kind'], self.look()['what']), ('same', 'used browser_snapshot'))

    def test_the_same_error_whatever_it_tries(self):
        for agent in ('claude', 'codex'):
            with self.subTest(agent):
                self.setUp(); self.begin(agent)
                for i, c in enumerate(('node a.js', 'npx tsx a.js', 'bun a.js', 'deno run a.js', 'node --require ts-node a.js', 'yarn node a.js')):
                    self.runs(1, c, f"node:internal/modules:{i}\nError: Cannot find module 'left-pad' at 10:00:0{i}")
                    self.runs(1, f'ls d{i}', f'file{i}', False)
                got = self.look(); self.assertEqual((got['kind'], got['times'], got['ask']), ('error', 6, False)); self.assertIn("Cannot find module 'left-pad'", got['what'])
                for i in range(3):
                    self.runs(1, f'node b{i}.js', "Error: Cannot find module 'left-pad'"' at 11:00:00')
                self.assertTrue(self.look()['ask'])

    def test_a_round_of_steps_again_and_again(self):
        self.begin()
        def round_():
            self.step('Read', {'file_path': '/w/src/cart.js'}, 'const rate = 1'); self.runs(1, 'npm run build', 'built in 3.2s', False); self.runs(1, 'curl -s localhost:3000/health', 'down', False)
        for _ in range(4): round_()
        self.none(); round_(); got = self.look()
        self.assertEqual((got['kind'], got['times'], got['steps'], got['end'], got['ask']), ('cycle', 5, 3, 'answer', False)); self.assertEqual(got['what'], 'read `/w/src/cart.js`, ran `npm run build`, ran `curl -s localhost:3000/health`')
        for _ in range(3): round_()
        self.assertTrue(self.look()['ask'])

    def test_go_on_is_never_asked_about_this_step_again_but_about_another(self):
        self.begin(); self.runs(9); self.assertTrue(self.look()['ask']); self.watch.go_on(); n = len(self.live.said); self.runs(12); self.look(); self.assertEqual(len(self.live.said), n)
        self.runs(9, 'npm run lint', 'error: 2 problems in src/app.js'); self.assertEqual((self.look()['what'], self.look()['ask']), ('ran `npm run lint`', True))

    def test_after_a_note_it_is_looked_at_anew(self):
        self.begin(); self.runs(9); self.look(); self.watch.start_over(); self.watch.floor = 0; n = len(self.live.said); self.runs(5); self.look(); self.assertEqual(len(self.live.said), n); self.runs(4); self.assertTrue(self.look()['ask'])

    def test_a_conversation_written_down_anew_in_another_file(self):
        self.begin(); self.runs(9); self.look(); old = (self.box / 's.jsonl').read_text(); self.watch.start_over(); n = len(self.live.said); (self.box / 'next.jsonl').write_text(old); self.look(); self.assertEqual(len(self.live.said), n)
        self.now = time.time(); self.runs(6, name='next.jsonl', after=1); self.assertEqual(self.look()['times'], 6)

    def test_a_first_sign_is_taken_back_once_it_moved_on(self):
        self.begin(); self.runs(6); self.look()
        for i in range(10): self.runs(1, f'cat f{i}', f'text {i}', False)
        self.assertEqual(self.look(), {'over': True})
        self.runs(6, 'npm run lint', 'error: two problems'); self.look(); self.step('Edit', {'file_path': '/w/a.js', 'old_string': 'a', 'new_string': 'b'}, 'The file /w/a.js has been updated.'); self.assertEqual(self.look(), {'over': True})

    def test_only_told_never_asks(self):
        self.watch = circles.Watch(aihub, {'id': 'bt_1', 'circles': 'tell'}, self.live); self.begin(); self.runs(30); self.look(); self.assertEqual({x['ask'] for x in self.live.said}, {False})

    def test_what_was_there_before_the_run_is_not_this_run_s(self):
        self.runs(5); self.begin(); self.runs(5); self.none(); self.runs(); self.assertEqual(self.look()['times'], 6)

    def test_what_leaves_the_computer_is_one_clean_line(self):
        self.live.values = ('hunter2horse',)
        self.begin(); self.runs(6, "curl -H 'Authorization: Bearer sk-ant-api03-" + 'A' * 60 + "' https://x.test/?p=hunter2horse\nsecond line of it", 'down', False); what = self.look()['what']
        self.assertNotIn('AAAA', what); self.assertNotIn('hunter2horse', what); self.assertNotIn('second', what)
        self.setUp(); self.begin(); self.runs(6, 'python3 - <<EOF\nprint("the whole program")\nEOF', 'x', False); self.assertEqual(self.look()['what'], 'ran `python3 -`')
        self.setUp(); self.begin(); self.runs(6, 'echo ' + 'word ' * 200, 'x', False); self.assertLessEqual(len(self.look()['what']), 200)
        self.setUp(); self.begin()
        with patch.object(aihub, 'secrets_in', lambda text: {'KEY'}): self.runs(6); self.assertEqual(self.look()['what'], '')
        self.setUp(); self.begin(); self.step('Read', {'file_path': '/w/a'}, 'PRIVATE TEXT')
        for _ in range(6): self.step('Read', {'file_path': '/w/a'}, 'PRIVATE TEXT')
        self.assertNotIn('PRIVATE', json.dumps(self.look()))

    def test_a_secret_at_the_place_of_the_cut(self):
        sec = 'Zq8vN3tLw5Rk2Xp9Hs4Jb7Mf'; parts = [sec[i:i + 5] for i in range(len(sec) - 4)]
        def check(*steps, held=False):
            for lead in range(0, 200, 7):   # wherever the line is cut
                with self.subTest(steps[0][0], lead=lead, held=held):
                    self.setUp(); self.live.values = () if held else (sec,); self.begin()
                    with patch.object(aihub, 'secrets_in', lambda text: {'KEY'} if sec in text else set()):
                        for _ in range(6):
                            for tool, args, said, bad in steps:
                                self.step(tool, {k: v.replace('LEAD', 'x' * lead) for k, v in args.items()}, said.replace('LEAD', 'x' * lead), bad)
                        what = self.look()['what']
                    self.assertEqual([p for p in parts if p in what], [], what)
        for held in (False, True):   # a secret of the project, and any value this computer keeps
            check(('Bash', {'command': f'psql --host LEAD --set=pw {sec} -c "select 1"'}, 'down', True), held=held)
            check(('Bash', {'command': f'login LEAD {sec}'}, 'refused', True), ('Bash', {'command': 'ls'}, 'a', False), held=held)   # each step of a cycle is cut shorter
            check(('WebFetch', {'url': f'https://u:{sec[:9]}?{sec[9:]}@LEAD.test/?a=b'}, 'text', False)) if held else None
            check(('Read', {'file_path': f'/w/LEAD/{sec}/a.txt'}, 'text', False), held=held)
        for held in (False, True):
            for lead in (60, 100, 118, 130, 139, circles.ANSWER - 20):
                with self.subTest(lead=lead, held=held):
                    self.setUp(); self.live.values = () if held else (sec,); self.begin()
                    with patch.object(aihub, 'secrets_in', lambda text: {'KEY'} if sec in text else set()):
                        for i in range(6): self.runs(1, f'node a{i}.js', f'{sec} Error: cannot log in ' + 'x' * lead + ' ' + sec)
                        what = (self.look() or {'what': ''})['what']
                    self.assertEqual([p for p in parts if p in what], [], what)
        self.setUp(); self.begin(); self.runs(6, 'curl -s https://api.example.com/v1/projects/alpha/status/and/more/of/it -H "X: ghp_' + 'a1B2' * 9 + '"', 'down', True); self.assertNotIn('ghp_', self.look()['what'])


class NoSignTests(Records):
    """What looks like a circle and is none."""
    def setUp(self):
        super().setUp(); self.begin()

    def test_a_test_after_an_edit(self):
        for agent, tool, args in (('claude', 'Edit', {'file_path': '/w/a.js', 'old_string': 'a', 'new_string': 'b'}), ('codex', 'apply_patch', {'input': '*** Begin Patch'})):
            with self.subTest(agent):
                self.setUp(); self.begin(agent)
                for i in range(12): self.runs(); self.step(tool, args, 'updated')
                self.none()

    def test_a_save_on_the_hub_in_between(self):
        for i in range(12): self.runs(); self.step('mcp__ai-workspace__patch_files', {'project_id': 'p', 'edits': [i]}, '{"revision": 4}')
        self.none()

    def test_a_command_that_changes_files_in_between(self):
        for i in range(12): self.runs(); self.runs(1, f"sed -i 's/a{i}/b/' src/a.js", '', False)
        self.none()

    def test_a_file_that_changed_without_a_word_of_it(self):
        self.now = time.time() - 200
        for i in range(8): self.runs(after=1)
        p = self.folder / 'src' / 'a.js'; p.parent.mkdir(); p.write_text('x')
        self.none()
        for i in range(8): self.now = time.time() + i; self.runs(after=1)
        os.utime(p, (time.time() - 60,) * 2); self.assertEqual(self.look()['kind'], 'same')

    def test_what_a_test_leaves_behind_is_no_change(self):
        self.runs(6); (self.folder / 'node_modules').mkdir(); (self.folder / 'node_modules' / 'x').write_text(''); (self.folder / 'coverage').mkdir(); (self.folder / 'coverage' / 'a.html').write_text(''); (self.folder / 'run.log').write_text('')
        self.assertEqual(self.look()['times'], 6)

    def test_a_job_whose_answer_moves_on(self):
        for i in range(15): self.runs(1, 'gh run view 123', f'build: {i * 7}% done', False)
        self.none()

    def test_a_job_that_only_waits(self):
        for i in range(15): self.runs(1, 'gh pr checks 12', 'build  pending  0  https://x.test', False)
        for i in range(15): self.runs(1, 'sleep 30; curl -s localhost/health', 'ok', False)
        for i in range(15): self.step('BashOutput', {'bash_id': 'b1'}, 'nothing new')
        self.none()

    def test_keys_and_buttons_whose_answer_is_always_the_same(self):
        for name in ('claude', 'codex'):
            self.setUp(); self.begin(name)
            for tool, args in (('mcp__playwright__browser_press_key', {'key': 'Tab'}), ('mcp__playwright__browser_click', {'element': 'Next page', 'ref': 'e12'}), ('mcp__chrome-devtools__click', {'uid': '1'}), ('mcp__playwright__browser_navigate_back', {}), ('mcp__puppeteer__puppeteer_fill', {'value': 'x'}),
                               ('mcp__playwright__browser_type', {'text': 'a'}), ('mcp__claude-in-chrome__computer', {'action': 'scroll'}), ('mcp__computer-use__left_click', {'coordinate': [1, 2]}), ('mcp__playwright__browser_wait_for', {'time': 2})):
                for _ in range(12): self.step(tool, args, '### Ran Playwright code')
            for _ in range(8): self.step('mcp__playwright__browser_click', {'ref': 'e12'}, 'ok'); self.step('mcp__playwright__browser_press_key', {'key': 'Enter'}, 'ok')
            self.none()

    def test_pictures_of_a_page_that_moves_on(self):
        shot = lambda n: [{'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': f'iVBOR{n}'}}]
        def go(pictures):
            for n in pictures:
                self.i += 1; self.write([{'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': f'p{self.i}', 'name': 'mcp__playwright__browser_take_screenshot', 'input': {}}]}}, {'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': f'p{self.i}', 'content': shot(n)}]}}])
        go(range(12)); self.none(); go([99] * 6); self.assertEqual(self.look()['times'], 6)   # the same picture six times is a sign

    def test_a_codex_command_that_runs_long(self):
        self.setUp(); self.begin('codex')
        for i in range(20): self.step('write_stdin', {'session_id': 7, 'chars': ''}, 'Chunk ID: 1\nWall time: 30 seconds\nProcess running with session ID 7\nOutput:\n')
        self.none()

    def test_one_long_step_and_a_step_nobody_answered(self):
        self.runs(5); self.write([{'type': 'assistant', 'cwd': str(self.folder), 'message': {'content': [{'type': 'tool_use', 'id': 'open', 'name': 'Bash', 'input': {'command': 'npm test'}}]}}]); self.none()

    def test_reading_many_files_and_parts_of_one(self):
        for i in range(30): self.step('Read', {'file_path': f'/w/f{i}.js'}, 'same text')
        for i in range(30): self.step('Read', {'file_path': '/w/big.js', 'offset': i * 100, 'limit': 100}, 'same text')
        self.none()

    def test_a_subagent_that_does_what_another_does(self):
        for n in range(4): self.runs(2, name=f's/subagents/agent-{n}.jsonl', isSidechain=True, agentId=str(n))
        self.runs(5); self.none()
        for n in range(8): self.runs(1, isSidechain=True, agentId=f'old{n}')   # older versions write them into the same file
        self.none()

    def test_failures_that_say_nothing_are_not_the_same_error(self):
        for i in range(12): self.runs(1, f'grep -r name{i} src', 'Exit code 1')
        for i in range(12): self.step('Grep', {'pattern': f'x{i}'}, 'No matches found')
        for i in range(12): self.runs(1, f'npm test -- part{i}', f'Exit code 1\n{i} failed, 20 passed')
        self.none()

    def test_the_same_again_but_far_apart(self):
        for i in range(8):
            self.runs(1, 'git status', 'nothing to commit', False)
            for j in range(12): self.step('Read', {'file_path': f'/w/{i}/{j}.js'}, f'{i} {j}')
        self.none()

    def test_thinking_and_talking_for_long(self):
        for i in range(50): self.write([{'type': 'assistant', 'cwd': str(self.folder), 'message': {'content': [{'type': 'thinking', 'thinking': 'Hm.'}, {'type': 'text', 'text': 'The same words again'}]}}])
        self.none()

    def test_lines_that_make_no_sense_and_too_much_at_once(self):
        self.box.mkdir(parents=True, exist_ok=True)
        with (self.box / 's.jsonl').open('a') as f: f.write('{"tool_result\n[1,2]\n"tool_"\n{"message":{"content":[{"type":"tool_result","tool_use_id":["x"]}]}}\n')
        self.none()
        with patch.object(circles, 'PIECE', 100): self.runs(8); self.none()

    def test_a_transcript_that_is_a_link_and_a_folder_too_big_to_look_through(self):
        self.runs(9); real = self.box / 's.jsonl'; real.rename(self.base / 'there.jsonl'); real.symlink_to(self.base / 'there.jsonl'); self.none()
        self.setUp(); self.begin(); self.runs(9)
        for i in range(9): (self.folder / str(i)).write_text('')
        with patch.object(circles, 'FILES', 5): self.none()

    def test_nobody_asked(self):
        w = circles.Watch(aihub, {'id': 'bt_1'}, self.live); before = threading.active_count()
        with w.during('claude', object(), self.folder): self.assertEqual(threading.active_count(), before)
        w = circles.Watch(aihub, {'id': 'bt_1', 'circles': 'ask'}, self.live)
        with w.during('agy', None, self.folder): self.assertEqual(threading.active_count(), before)


class PrintedTests(unittest.TestCase):
    """OpenCode: what it prints about its tools."""
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.folder = Path(d.name)
        self.live = FakeLive(); self.watch = circles.Watch(aihub, {'id': 'bt_1', 'circles': 'ask'}, self.live)
        cm = self.watch.during('opencode', None, self.folder)
        with patch.object(circles, 'EVERY', 3600): cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def say(self, *lines):
        for x in lines: self.watch.line(x + '\n')

    def look(self):
        self.watch.printed.at -= 5; self.watch.look(); return self.live.said[-1] if self.live.said else None

    def test_both_ways_it_writes_a_command(self):
        for lead in ('\x1b[0m$\x1b[0m ', '\x1b[91m\x1b[1m|\x1b[0m\x1b[90m Bash    \x1b[0m '):
            with self.subTest(lead):
                self.setUp(); self.say('> build - deepseek-v4', '')
                for i in range(6): self.say(lead + 'npm test', '', f'x total ({i} ms)', "TypeError: undefined is not a function", '', chr(0x2192) + f' Read src/{i}.js')
                got = self.look(); self.assertEqual((got['kind'], got['what'], got['times'], got['end']), ('same', 'ran `npm test`', 6, 'error'))
                for i in range(3): self.say(lead + 'npm test', '', 'x total (9 ms)', "TypeError: undefined is not a function", '')
                self.assertTrue(self.look()['ask'])

    def test_what_it_does_not_print_is_never_the_same(self):
        for i in range(20): self.say(chr(0x2192) + ' Read src/a.js', chr(0x2731) + ' Grep "x" 0 matches')
        self.assertIsNone(self.look())

    def test_an_edit_in_between_and_different_answers(self):
        for i in range(12): self.say('$ npm test', 'Error: bad thing', chr(0x2190) + ' Edit src/a.js', '- a', '+ b')
        for i in range(12): self.say('$ make', f'step {i} of 12')
        self.assertIsNone(self.look())


AGENT = r'''#!%(python)s
"""Repeats one step for as long as it is told, writing it down as Claude Code does."""
import json, os, re, sys, time, uuid
from pathlib import Path
name, args, cwd = Path(sys.argv[0]).name, sys.argv[1:], os.getcwd(); home = Path(os.environ['FAKE_HOME']); said = Path('TASK.md').read_text().split('---', 2)[1].strip()
with (home / 'argv.log').open('a') as f: f.write(json.dumps([name, *args]) + '\n')
box = home / '.claude' / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', cwd); box.mkdir(parents=True, exist_ok=True); path = box / (str(uuid.uuid4()) + '.jsonl')
n = 2 if '--continue' in args else int(re.search(r'steps (\d+)', said).group(1))
now = lambda: time.strftime('%%Y-%%m-%%dT%%H:%%M:%%S.000Z', time.gmtime())
for i in range(n):
    if name == 'opencode':
        print('$ npm test\n\nError: it is broken\n', file=sys.stderr, flush=True)
    else:
        with path.open('a') as f:
            f.write(json.dumps({'type': 'assistant', 'cwd': cwd, 'timestamp': now(), 'message': {'id': 'm%%d' %% i, 'content': [{'type': 'text', 'text': 'Trying once more'}, {'type': 'tool_use', 'id': 't%%d' %% i, 'name': 'Bash', 'input': {'command': 'npm test'}}]}}) + '\n')
            f.write(json.dumps({'type': 'user', 'cwd': cwd, 'timestamp': now(), 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't%%d' %% i, 'is_error': True, 'content': 'Exit code 1\nError: it is broken'}]}}) + '\n')
    time.sleep(0.05)
if 'patch' in said: Path('hub-changes.patch').write_text('half')
if n > 5: time.sleep(float(os.environ.get('FAKE_REST', '0')))
print(name + ' is done')
'''


@unittest.skipIf(sys.platform == 'win32', 'stand-in agents are scripts')
class CirclePauseTests(Base):
    """Whole tasks, through tasks.run: the hub hears of it, pauses the run, and its owner answers (or not)."""
    def setUp(self):
        super().setUp()
        self.home, self.bin = self.temp / 'home', self.temp / 'bin'
        self.home.mkdir(); self.bin.mkdir()
        for name in ('claude', 'opencode'):
            p = self.bin / name; p.write_text(AGENT % {'python': sys.executable}); p.chmod(p.stat().st_mode | stat.S_IXUSR)
        env = {'FAKE_HOME': str(self.home), 'HOME': str(self.home), 'PATH': str(self.bin), 'CLAUDE_CONFIG_DIR': str(self.home / '.claude'), 'FAKE_REST': '60'}
        self.stack.enter_context(patch.dict(os.environ, env)); self.stack.enter_context(patch.object(modelswitch, 'load_config', lambda: {'chain': []}))
        self.stack.enter_context(patch.object(circles, 'EVERY', 0.2)); self.settings(mode='ask')
        self.done, self.seen, self.can, self.states, self.live, self.hours = [], [], [], [], '', 2

    def go(self, said, id, answers=(), agent='claude', old_hub=False, **more):
        """answers: the steers that follow the pause, once it is done."""
        waiting = []
        def live(handoff_id, chunk='', state='', done=(), can=(), circle=None, **_):
            self.live += chunk or ''; self.done += done or []; self.can = list(can or self.can); self.states.append(state)
            if circle and old_hub: raise RuntimeError("prompt_handoff_live() got an unexpected keyword argument 'circle'")
            out = []
            if circle:
                self.seen.append(circle)
                if circle.get('ask'): out.append({'id': 'st_p', 'kind': 'pause', 'text': 'circle'}); waiting.extend(answers)
            if any(d['id'] == 'st_p' for d in done or []): out += waiting; waiting.clear()
            return {'steers': out, 'watching': True, 'every': 2, 'pause_hours': self.hours}
        t = dict({'id': id, 'from_device': 'web', 'from_label': 'Web portal', 'prompt': said, 'agent': agent, 'created': 0, 'status': 'pending', 'background': True, 'circles': 'ask'}, **more)
        api = self.hub({'prompt_handoff_get': t, 'prompt_handoff_claim': dict(t, status='claimed'), 'prompt_handoff_report': {}, 'prompt_handoff_reply': {}, 'prompt_handoff_live': live})
        tasks.run(aihub, id, ms=modelswitch); got = api.ops('prompt_handoff_reply'); self.assertLessEqual(len(got), 1)
        return got[0]['reply'] if got else None

    def results(self): return {d['id']: d['result'] for d in self.done}

    def test_paused_and_stopped_by_its_owner(self):
        for agent in ('claude', 'opencode'):
            with self.subTest(agent):
                self.setUp(); text = self.go('steps 12', 'bt_a', [{'id': 'st_1', 'kind': 'wrap', 'text': 'circle'}], agent)
                self.assertEqual(self.results(), {'st_p': 'done', 'st_1': 'done'}); self.assertIn('paused', self.states); self.assertIn('circles', self.can)
                self.assertEqual((self.seen[-1]['what'], self.seen[-1]['ask'], self.seen[-1]['end']), ('ran `npm test`', True, 'error'))
                self.assertIn('AI Hub stopped this run because it went in circles', text); self.assertIn('it went in circles; the agent stopped', self.live)
                if agent == 'claude': self.assertTrue(text.startswith('Trying once more'), text)

    def test_go_on_ends_as_any_run_and_is_not_asked_again(self):
        with patch.dict(os.environ, {'FAKE_REST': '1'}): text = self.go('steps 12', 'bt_b', [{'id': 'st_1', 'kind': 'resume', 'text': ''}])
        self.assertTrue(text.startswith('claude is done'), text); self.assertEqual(sum(bool(x.get('ask')) for x in self.seen), 1); self.assertEqual(self.results(), {'st_p': 'done', 'st_1': 'done'})

    def test_a_note_carries_the_same_conversation_on(self):
        text = self.go('steps 12', 'bt_c', [{'id': 'st_1', 'kind': 'nudge', 'text': 'Read cart.js first.'}]); self.assertTrue(text.startswith('claude is done'), text)
        argv = [json.loads(x) for x in (self.home / 'argv.log').read_text().splitlines()]; self.assertIn('--continue', argv[-1]); self.assertIn('Read cart.js first.', ' '.join(argv[-1])); self.assertEqual(len(argv), 2)

    def test_move_to_review_hands_back_what_there_is(self):
        text = self.go('steps 12', 'bt_d', [{'id': 'st_1', 'kind': 'wrap', 'text': ''}]); self.assertIn('stopped this run early to move it to review', text)

    def test_nobody_answers_so_it_ends_and_nothing_is_saved(self):
        self.hours = 0.0003; saved = []
        with patch.object(tasks, '_hub_save', side_effect=lambda *a: saved.append(a) or ''):
            folder = aihub.CONFIG.with_name('tasks') / 'bt_e'; folder.mkdir(parents=True); (folder / 'hub-changes.patch').write_text('half'); os.utime(folder / 'hub-changes.patch', (1, 1)); text = self.go('steps 12', 'bt_e', project='p1')
        self.assertIn('because it went in circles', text); self.assertIn('nobody answered for', self.live); self.assertNotIn('goes on by itself', self.live); self.assertEqual(saved, []); self.assertIn('That was not saved', text)

    def test_the_time_it_is_paused_does_not_count(self):
        def later():
            time.sleep(3); live = task_live.current('bt_f'); live.steers.append({'id': 'st_1', 'kind': 'wrap', 'text': 'circle'})
        threading.Thread(target=later, daemon=True).start()
        with patch.object(tasks, 'MINUTES', 2.5 / 60): text = self.go('steps 12', 'bt_f')
        self.assertIn('went in circles', text)

    def test_a_person_s_own_pause_at_the_same_moment_and_a_price_stop(self):
        text = self.go('steps 12', 'bt_g', [{'id': 'st_2', 'kind': 'pause', 'text': ''}, {'id': 'st_1', 'kind': 'resume', 'text': ''}, {'id': 'st_3', 'kind': 'wrap', 'text': 'price'}])
        self.assertIn('because of the price limit', text); self.assertEqual(set(self.results().values()), {'done'})

    def test_a_run_that_cannot_be_paused_says_so_and_is_stopped(self):
        with patch.object(task_live.Controls, 'pause', side_effect=OSError('docker compose pause failed')): text = self.go('steps 12', 'bt_h', [{'id': 'st_1', 'kind': 'wrap', 'text': 'circle'}])
        self.assertEqual(self.results(), {'st_p': 'failed', 'st_1': 'done'}); self.assertIn('went in circles', text)

    def test_a_hub_that_says_nothing_or_was_put_back(self):
        with patch.dict(os.environ, {'FAKE_REST': '0.5'}):
            text = self.go('steps 12', 'bt_i', circles=None); self.assertEqual((text[:14], self.seen, 'circles' in self.can), ('claude is done', [], False))
            text = self.go('steps 12', 'bt_j', old_hub=True); self.assertEqual((text[:14], 'circles' in self.can, self.done), ('claude is done', False, []))

    def test_quick_tasks_and_conversations_are_not_looked_at(self):
        for more in ({'from_device': 'pc-1'}, {'talk': {'id': 't1'}}):
            with self.subTest(more), task_live.watch(aihub, dict({'id': 'bt_k', 'from_device': 'web', 'circles': 'ask'}, **more)) as live: self.assertTrue(live is None or live.circles is None)


class DockerCircleTests(unittest.TestCase):
    """project_worker.py: a stopped worker's change is only staged, and says why; what looks after it goes around its work, not its review."""
    def test_the_words_and_nothing_checked(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); hub, stages = ReviewHub(), []; task = {'id': 'bt_p1', 'from_device': 'web', 'project': 'p1', 'prompt': 'Do it.', 'circles': 'ask'}
        with patch.object(tasks, '_check_lease', lambda *a, **k: None), task_live.watch(hub, task) as live:
            def run(h, t, folder, opts, review=None): live.priced = live.circled = live.wrapped = True; return 'What it said', 'patch', 7
            with patch.object(pw, '_run_falling_back', side_effect=run), patch('aihubclient.hub_patch.split', return_value=[]), patch.object(pw, '_stage', side_effect=lambda h, t, rev, label, edits, report, checked: stages.append(report) or ({'id': 'prop_1'}, report)), \
                    patch.object(tasks, '_hub_save', side_effect=AssertionError('saved')), patch.object(pw, '_integration', side_effect=AssertionError('checked')):
                text = pw.execute(hub, task, Path(d.name), dict(opencode_review='direct'))
        self.assertIn('Stopped because it went in circles, so this change may be unfinished', text); self.assertNotIn('price', text); self.assertEqual(len(stages), 1)

    def test_a_pause_that_comes_after_the_work_is_not_put_on_its_review(self):
        live = task_live.Live(aihub, 'bt_1'); live.steers = [{'id': 'st_p', 'kind': 'pause', 'text': 'circle'}]; review = task_live.ReviewLive(live)
        self.assertEqual(review.take(), []); self.assertEqual(live.done, [{'id': 'st_p', 'result': 'failed', 'detail': 'The agent had already finished its run'}])

    def test_where_it_looks(self):
        class W: review = None; plan = None; folder = '/x'; runtime = {'folder': 'y'}; task = {'id': 'bt_1'}
        live = task_live.Live(aihub, 'bt_1'); seen = []; live.circles = circles.Watch(aihub, {'id': 'bt_1', 'circles': 'ask'}, live); live.circles.during = lambda *a: seen.append(a)
        with patch.dict(task_live._current, {'bt_1': live}):
            pw._circles(W); self.assertEqual(seen, [('opencode', None, Path('/x/y'))])
            W.plan = type('P', (), {'engine': 'claude', 'home': '/h'}); pw._circles(W); self.assertEqual((seen[1][0], str(seen[1][1].base)), ('claude', '/h/claude/projects'))
            W.review = (1, 'p'); pw._circles(W); self.assertEqual(len(seen), 2)
        w = type('W', (), {'plan': type('P', (), {'engine': 'claude'}), 'model': 'claude/opus', 'task': {'circles': 'ask'}}); self.assertIn('CLAUDE_CONFIG_DIR=/task/plan-home/claude', worker_plans.command(w)[0]); w.task = {}; self.assertNotIn('CLAUDE_CONFIG_DIR', worker_plans.command(w)[0])


if __name__ == '__main__':
    unittest.main()
