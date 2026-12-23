"""Waking a sleeping computer (client aihub-1.97.0, hub 1.258.0, aihubclient/wake.py): off until switched on here, the hub gets only what a switch needs
and forgets it, a signal goes to this computer's own network alone and only for one card's address, and a job keeps the computer awake until it ends or
dies. Every signal in here goes to a local test socket; systemd-inhibit is a stand-in."""
import contextlib
import io
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import answers, cli, receiver, wake

CARD = dict(name='eth0', mac='02:42:ac:11:00:02', address='192.168.7.5', net='192.168.7.0/24', broadcast='192.168.7.255', link='cable', armed='yes')
STAND_IN = '''#!/bin/sh
[ -n "$REFUSED" ] && { echo "Access denied" >&2; exit 1; }
echo "held $1 $*" >> "%s"
while [ $# -gt 0 ]; do case "$1" in --*) shift;; *) break;; esac; done
"$@"
echo released >> "%s"
'''


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp()); self.calls, self.target, self.fault, self.logged = [], {}, '', []
        for name, value in (('CONFIG', self.dir / 'config.json'), ('AGENT_CONFIG', self.dir / 'agent.json'), ('api', self.api), ('log', self.logged.append)):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        aihub.save(aihub.CONFIG, dict(url='https://hub.test', token='aih_x'))
        self.terminal, self.answer = True, {}
        for p in (patch.object(wake, 'card', lambda hub: dict(CARD)), patch.object(answers, '_terminal', lambda: self.terminal), patch.dict(os.environ)):
            p.start(); self.addCleanup(p.stop)
        for k in answers.INSIDE: os.environ.pop(k, None)   # these tests may be run by an agent

    def api(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args))
        if self.fault:
            raise RuntimeError(self.fault)
        return dict(self.target) if op == 'wake_target' else dict(self.answer)

    def main(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            wake.main(aihub.HERE, list(argv))
        return out.getvalue()

    def reports(self):
        return [a['data'] for op, a in self.calls if op == 'wake_report']


class SwitchTests(Base):
    def test_off_as_installed_and_nothing_is_said_to_the_hub(self):
        self.assertEqual(wake.settings(aihub.HERE), wake.OFF); aihub.report_wake(); self.assertEqual(self.calls, [])
        for bad in ({'wake': True}, {'wake': {'send': 'yes', 'be_woken': 1}}, {'wake': []}):
            aihub.save(aihub.AGENT_CONFIG, dict(projects={}, **bad)); self.assertEqual(wake.settings(aihub.HERE), wake.OFF)
        self.assertEqual(wake.task(aihub.HERE, dict(name='w1'), {})[0], 'skipped'); self.assertEqual(self.calls, [])

    def test_on_says_what_it_found_and_each_switch_tells_only_what_it_needs(self):
        with patch.object(wake, 'can_hold', lambda: ''): said = self.main('on')
        self.assertIn('can be woken over its cable (eth0, hardware address ending in 00:02)', said); self.assertNotIn('02:42', said + self.main('status')); self.assertIn('may wake your other computers on this network', said); self.assertIn('Off again: aihub.py wake off', said)
        self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['wake'], dict(be_woken=True, send=True))
        self.assertEqual(self.reports(), [dict(send=True, be_woken=True, net='192.168.7.0/24', card='eth0', link='cable', mac='02:42:ac:11:00:02', armed='yes', takes=[], asked=True)])
        self.main('on', '--only', 'send'); self.assertEqual(self.reports()[-1], dict(send=True, be_woken=False, net='192.168.7.0/24', card='eth0', link='cable', asked=True))   # a sender's own address is nobody's business
        with patch.object(wake, 'can_hold', lambda: 'systemd-inhibit is not on this computer'): self.assertIn('is not on this computer', self.main('on', '--only', 'be-woken'))
        self.assertEqual(wake.settings(aihub.HERE), dict(be_woken=True, send=False))

    def test_off_makes_the_hub_forget_also_when_it_was_away(self):
        with patch.object(wake, 'can_hold', lambda: ''): self.main('on')
        self.fault = 'no connection'; self.assertIn('told at the next check-in', self.main('off')); self.assertNotIn('wake', aihub.load(aihub.AGENT_CONFIG)); self.fault = ''; self.calls.clear()
        aihub.report_wake(); self.assertEqual(self.reports(), [{}]); aihub.report_wake(); self.assertEqual(len(self.calls), 1)   # once is enough
        self.assertIn('Waking is off here', self.main('status'))
        self.calls.clear(); self.assertIn('wakes it no more', self.main('off')); self.assertEqual(self.reports(), [{}])   # also from a client that never had it on: an earlier one on this computer may have

    def test_an_agent_cannot_switch_it_on(self):
        for name in ('CLAUDECODE', 'CODEX_THREAD_ID', 'OPENCODE', 'GEMINI_CLI', 'CURSOR_AGENT', 'AIHUB_UNATTENDED'):
            with patch.dict(os.environ, {name: '1'}), self.assertRaisesRegex(RuntimeError, 'run it yourself'): self.main('on')
        self.terminal = False   # an agent that list does not know, or a program
        for more in ([], ['--only', 'send'], ['--only', 'be-woken']):
            with self.assertRaisesRegex(RuntimeError, 'takes a terminal'): self.main('on', *more)
        self.assertEqual((wake.settings(aihub.HERE), self.calls, (self.dir / 'wake.json').exists()), (wake.OFF, [], False))
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(send=True))); self.main('status'); self.main('off'); self.assertEqual(wake.settings(aihub.HERE), wake.OFF)   # off is for anybody

    def test_off_in_one_client_ends_it_in_the_other_and_on_wins_again(self):
        with patch.object(wake, 'can_hold', lambda: ''):
            self.fault = 'no connection'; self.main('on'); self.fault = ''; aihub.report_wake(); self.assertIs(self.reports()[-1]['asked'], True)   # said while the hub was away: it is still a person's word when it arrives
            with patch.object(wake.time, 'time', lambda: time.monotonic() + 9e9): self.answer = dict(kept=False, off=True); aihub.report_wake()   # the daily repeat
        self.assertNotIn('asked', self.reports()[-1]); self.assertEqual(wake.settings(aihub.HERE), wake.OFF); self.assertIn('switched off on this computer in another one', self.logged[-1])
        n = len(self.calls); aihub.report_wake(); self.assertEqual(len(self.calls), n); self.answer = {}; self.main('on', '--only', 'send'); self.assertIs(self.reports()[-1]['asked'], True)

    def test_whose_tasks_run_here_without_a_question(self):
        def said(tasks): aihub.save(aihub.AGENT_CONFIG, dict(projects={}, tasks=tasks, wake=dict(be_woken=True))); return wake.takes(aihub.HERE)
        for asks in ({}, dict(mode='ask', **{'from': ['*']}), dict(mode='off', **{'from': ['web']}), dict(mode='auto'), dict(mode='auto', **{'from': 'web'}), ['auto']): self.assertEqual(said(asks), [], asks)
        self.assertEqual(said(dict(mode='auto', **{'from': ['Laptop ', 'web', 5, '']})), ['laptop', 'web']); aihub.report_wake(); self.assertEqual(self.reports()[-1]['takes'], ['laptop', 'web'])
        self.assertEqual(said(dict(mode='auto', **{'from': ['x', '*']})), ['*']); aihub.report_wake(); self.assertEqual(self.reports()[-1]['takes'], ['*'])   # told when it changes
        with patch.object(wake, 'can_hold', lambda: ''): self.assertNotIn('Quick tasks do not', self.main('status')); said({}); self.assertIn('Quick tasks do not wake it', self.main('status'))

    def test_a_new_key_or_another_hub_is_told_at_once(self):
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(send=True)))
        for conf in (dict(url='https://hub.test', token='aih_x'), dict(url='https://hub.test', token='aih_new'), dict(url='https://other.test', token='aih_new')):
            aihub.save(aihub.CONFIG, conf); self.calls.clear(); aihub.report_wake(); aihub.report_wake(); self.assertEqual(len(self.reports()), 1, conf)
        self.assertNotIn('aih_', (self.dir / 'wake.json').read_text())

    def test_a_vpn_that_is_up_takes_nothing_away(self):
        with patch.object(wake, 'can_hold', lambda: ''): self.main('on')
        self.calls.clear(); vpn = patch.object(wake, 'card', lambda hub: dict(CARD, name='ztabc', net='10.147.17.0/24', link='virtual'))
        with vpn: aihub.report_wake(); aihub.save(aihub.CONFIG, dict(url='https://hub.test', token='aih_new')); aihub.report_wake(); self.assertEqual(self.reports(), [])
        aihub.save(aihub.CONFIG, dict(url='https://hub.test', token='aih_new')); aihub.report_wake(); [had] = self.reports(); self.assertEqual(had['link'], CARD['link']); mark = aihub.load(self.dir / 'wake.json')
        aihub.save(self.dir / 'wake.json', dict(mark, at=time.time() - wake.AGAIN - 5)); self.calls.clear()
        with vpn: aihub.report_wake(); aihub.report_wake()
        self.assertEqual(self.reports(), [had]); self.calls.clear()   # once a day the same again: the hub forgets a card that is not repeated
        with vpn: self.main('on', '--only', 'send')   # what a person says there is told
        self.assertEqual(self.reports(), [dict(send=True, be_woken=False, net='10.147.17.0/24', card='ztabc', link='virtual', asked=True)])
        (self.dir / 'wake.json').unlink(); aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(be_woken=True))); self.calls.clear()
        with vpn: aihub.report_wake()
        self.assertEqual(self.calls, [])   # an empty report would say "off"

    def test_a_check_in_repeats_nothing_that_did_not_change(self):
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(send=True))); aihub.report_wake(); aihub.report_wake(); self.assertEqual(len(self.calls), 1)
        with patch.object(wake, 'card', lambda hub: dict(CARD, net='10.0.0.0/24')): aihub.report_wake()
        self.assertEqual(self.reports()[-1]['net'], '10.0.0.0/24')
        n = len(self.calls)
        with patch.object(wake, 'card', lambda hub: None): aihub.report_wake()   # offline just now: the hub keeps what it has, and what somebody chose there
        self.assertEqual(len(self.calls), n)

    def test_an_older_hub_and_a_broken_look_cost_nothing(self):
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(send=True))); self.fault = 'Unknown operation'; aihub.report_wake(); self.assertEqual(self.logged, []); self.assertFalse((self.dir / 'wake.json').exists())
        self.assertIn('does not wake computers yet', self.main('on', '--only', 'send')); self.main('off'); self.assertFalse((self.dir / 'wake.json').exists())   # nothing is repeated to it for ever
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(send=True)))
        with patch.object(wake, 'card', side_effect=OSError('gone')): aihub.report_wake()
        self.assertIn('gone', self.logged[-1])

    def test_a_virtual_card_is_never_woken(self):
        with patch.object(wake, 'card', lambda hub: dict(CARD, link='virtual')):
            self.assertIn('may still wake others', self.main('on')); self.assertEqual(wake.settings(aihub.HERE), dict(be_woken=False, send=True))
            with self.assertRaisesRegex(RuntimeError, 'virtual card'): self.main('on', '--only', 'be-woken')
        with patch.object(wake, 'card', lambda hub: None), self.assertRaisesRegex(RuntimeError, 'Nothing was changed'): self.main('on')

    def test_the_command_is_there(self):
        self.assertIn('wake', cli.STANDALONE); r = subprocess.run([sys.executable, str(Path(aihub.__file__).resolve()), '--config', str(self.dir / 'other' / 'config.json'), 'wake', 'status'], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('Waking is off here', r.stdout)


class SignalTests(Base):
    def setUp(self):
        super().setUp(); aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(send=True)))
        self.ear = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.addCleanup(self.ear.close); self.ear.bind(('127.255.255.255' if sys.platform.startswith('linux') else '127.0.0.1', 0)); self.ear.settimeout(10)
        p = patch.object(wake, 'PORT', self.ear.getsockname()[1]); p.start(); self.addCleanup(p.stop)
        self.here = dict(CARD, address='127.0.0.1', net='127.0.0.0/8', broadcast=self.ear.getsockname()[0])

    def test_the_bytes_three_times_to_the_own_network(self):
        self.target = dict(mac='02-42-AC-11-00-09', net='127.0.0.0/8')
        with patch.object(wake, 'card', lambda hub: dict(self.here)): status, said = wake.task(aihub.HERE, dict(kind='wake', name='w1', project='', revision=None), {})
        self.assertEqual((status, said), ('done', 'Signal sent on 127.0.0.0/8 (eth0)')); self.assertEqual(self.calls, [('wake_target', dict(id='w1'))])
        for _ in range(3): self.assertEqual(self.ear.recvfrom(200)[0], b'\xff' * 6 + bytes.fromhex('0242ac110009') * 16)
        self.ear.settimeout(0.5); self.assertRaises(OSError, self.ear.recvfrom, 200)

    def test_what_is_refused(self):
        sent = []
        with patch.object(wake, 'card', lambda hub: dict(self.here)), patch.object(wake.socket.socket, 'sendto', lambda *a: sent.append(a), create=True):
            for mac in ('ff:ff:ff:ff:ff:ff', '01:00:5e:00:00:01', '33:33:00:00:00:01', '00:00:00:00:00:00', '02:42:ac:11:00', '02:42:ac:11:00:02:03', 'x', '', None, 5, ['02:42:ac:11:00:02']):
                self.target = dict(mac=mac, net='127.0.0.0/8', broadcast='8.8.8.8', port=7)
                with self.assertRaisesRegex(RuntimeError, 'nothing was sent'): wake.task(aihub.HERE, dict(name='w1'), {})
            self.target = dict(mac='02:42:ac:11:00:09', net='10.0.0.0/8'); self.assertEqual(wake.task(aihub.HERE, dict(name='w1'), {})[0], 'skipped')
        self.assertEqual(sent, [])
        with patch.object(wake, 'card', lambda hub: None): self.assertEqual(wake.task(aihub.HERE, dict(name='w1'), {})[0], 'failed')

    def test_the_receiver_knows_the_task(self):
        self.target = dict(mac='02:42:ac:11:00:09', net='127.0.0.0/8')
        with patch.object(wake, 'card', lambda hub: dict(self.here)): self.assertEqual(aihub.handle_task(dict(id='t1', kind='wake', name='w1', project='', revision=None), {'projects': {}})[0], 'done')
        self.assertFalse(aihub.client_part('receiver_jobs').is_long(aihub.HERE, dict(id='t1', kind='wake'), {}))   # done inside the loop, beside no job


@unittest.skipUnless(sys.platform.startswith('linux'), 'reads /sys/class/net')
class CardTests(unittest.TestCase):
    def setUp(self):
        self.net = Path(tempfile.mkdtemp())
        p = patch.object(wake, 'NET', self.net); p.start(); self.addCleanup(p.stop)

    def test_the_card_of_a_virtual_machine(self):
        for n, driver in enumerate(('virtio_net', 'hv_netvsc', 'vmxnet3', 'xen-netfront', 'e1000e')):
            self.put(f'eth{n}', '02:42:ac:11:00:02', 'enabled'); d = self.net / 'drivers' / driver; d.mkdir(parents=True); (self.net / f'eth{n}' / 'device' / 'driver').symlink_to(d)
            self.assertEqual(wake._linux_look(f'eth{n}', '255.255.255.0')['link'], 'cable' if driver == 'e1000e' else 'virtual', driver)

    def put(self, name, mac, wakeup=None, device=True, **dirs):
        d = self.net / name; d.mkdir(); (d / 'address').write_text(mac + '\n')
        if device: (d / 'device' / 'power').mkdir(parents=True)
        if wakeup: (d / 'device' / 'power' / 'wakeup').write_text(wakeup + '\n')
        for x in dirs: (d / x).mkdir()

    def test_cable_wifi_bridge_and_virtual(self):
        self.put('eth0', '02:42:ac:11:00:02', 'enabled'); self.put('wlan0', '02:42:ac:11:00:03', 'disabled', wireless=1); self.put('veth9', '02:42:ac:11:00:04', device=False); self.put('br0', '02:42:ac:11:00:05', device=False, brif=1)
        for x in ('eth0', 'veth9'): (self.net / 'br0' / 'brif' / x).mkdir()
        look = lambda n: {k: v for k, v in wake._linux_look(n, '255.255.255.0').items() if k in ('name', 'link', 'armed', 'mac')}
        self.assertEqual(look('eth0'), dict(name='eth0', mac='02:42:ac:11:00:02', link='cable', armed='yes')); self.assertEqual((look('wlan0')['link'], look('wlan0')['armed']), ('wifi', 'no'))
        self.assertEqual((look('veth9')['link'], look('veth9')['armed']), ('virtual', '')); self.assertEqual(look('br0'), look('eth0'))   # a bridge is woken through the card in it

    def test_the_card_on_the_way_to_the_hub_else_to_the_outside(self):
        hub = type('Hub', (), dict(CONFIG=None, load=staticmethod(lambda p: dict(url='http://localhost:8080/ai'))))()
        ways = {'localhost': '127.0.0.1', '192.0.2.1': '192.168.7.5'}; look = lambda a: dict(name='eth0', mac='02:42:AC:11:00:02', mask='255.255.255.0', link='cable', armed='') if a == '192.168.7.5' else None
        with patch.object(wake, '_own_address', lambda h, p: ways.get(h, '')), patch.object(wake, '_linux_card', look):
            self.assertEqual(wake.card(hub), dict(CARD, armed=''))
            ways['localhost'] = '100.64.0.3'; self.assertEqual(wake.card(hub)['net'], '192.168.7.0/24')   # a VPN's card has no hardware address
            ways['192.0.2.1'] = ''; self.assertIsNone(wake.card(hub))
            both = lambda a: dict(name='ztabc', mac='02:11:22:33:44:55', mask='255.255.255.0', link='virtual', armed='') if a == '10.147.17.9' else look(a)
            with patch.object(wake, '_linux_card', both):   # a VPN with a hardware address of its own: the real card beside it, and the VPN's only where there is no other
                ways.update({'localhost': '10.147.17.9', '192.0.2.1': '192.168.7.5'}); self.assertEqual(wake.card(hub), dict(CARD, armed=''))
                ways['192.0.2.1'] = '10.147.17.9'; self.assertEqual((wake.card(hub)['name'], wake.card(hub)['link']), ('ztabc', 'virtual'))
        with patch.object(wake, '_own_address', lambda h, p: '192.168.7.5'):
            for mask in ('255.255.255.255', '0.0.0.0'):
                with patch.object(wake, '_linux_card', lambda a: dict(look(a), mask=mask)): self.assertIsNone(wake.card(hub))

    def test_windows_and_mac_answers_are_read(self):
        with patch.object(wake, '_run', lambda argv: '{"virtual":false,"prefix":24,"mac":"02-42-AC-11-00-02","kind":"Native 802.11","name":"WLAN"}'): r = wake._windows_card('192.168.7.5')
        self.assertEqual((r['name'], wake.clean_mac(r['mac']), r['mask'], r['link']), ('WLAN', '02:42:ac:11:00:02', 24, 'wifi'))
        says = {'ifconfig': 'lo0: flags=1<UP>\n\tinet 127.0.0.1 netmask 0xff000000\nen0: flags=8863<UP>\n\tether 02:42:ac:11:00:02\n\tinet 192.168.7.5 netmask 0xffffff00 broadcast 192.168.7.255\n', 'networksetup': 'Hardware Port: Wi-Fi\nDevice: en0\nEthernet Address: x\n'}
        with patch.object(wake, '_run', lambda argv: says[argv[0]]): r = wake._mac_card('192.168.7.5')
        self.assertEqual((r['name'], r['mac'], r['mask'], r['link']), ('en0', '02:42:ac:11:00:02', '255.255.255.0', 'wifi'))


@unittest.skipUnless(sys.platform.startswith('linux'), 'the stand-in is for systemd-inhibit')
class AwakeTests(Base):
    def setUp(self):
        super().setUp(); self.book = self.dir / 'book'; tool = self.dir / 'bin' / 'systemd-inhibit'; tool.parent.mkdir(); tool.write_text(STAND_IN % (self.book, self.book)); tool.chmod(0o755)
        p = patch.dict(os.environ, PATH=f"{tool.parent}:{os.environ['PATH']}"); p.start(); self.addCleanup(p.stop)
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(be_woken=True)))

    def lines(self): return self.book.read_text().split('\n')[:-1] if self.book.exists() else []

    def until(self, n):
        for _ in range(300):
            if len(self.lines()) >= n: return
            time.sleep(0.05)
        self.fail(f'waited too long: {self.lines()}')

    def test_held_while_it_runs_and_let_go_after_a_fault(self):
        with self.assertRaisesRegex(RuntimeError, 'the job broke'):
            with wake.awake(aihub.HERE): self.until(1); self.assertIn('--what=sleep', self.lines()[0]); raise RuntimeError('the job broke')
        self.until(2); self.assertEqual(self.lines()[1], 'released')
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, wake=dict(send=True)))
        with wake.awake(aihub.HERE): pass
        self.assertEqual(len(self.lines()), 2)   # only a computer that may be woken is held

    def test_let_go_when_the_process_is_killed(self):
        code = "import sys; sys.path.insert(0, sys.argv[1]); import aihub, time; from pathlib import Path; aihub.AGENT_CONFIG = Path(sys.argv[2])\nwith aihub.client_part('wake').awake(aihub.HERE): print('on', flush=True); time.sleep(120)"
        run = subprocess.Popen([sys.executable, '-c', code, str(Path(aihub.__file__).resolve().parent), str(aihub.AGENT_CONFIG)], stdout=subprocess.PIPE, text=True); self.assertEqual(run.stdout.readline().strip(), 'on'); self.until(1)
        os.kill(run.pid, signal.SIGKILL); run.wait(10); run.stdout.close(); self.until(2); self.assertEqual(self.lines()[1], 'released')

    def test_a_computer_that_cannot_be_held_still_works(self):
        ran = []
        with patch.dict(os.environ, PATH=str(self.dir / 'empty')):
            with wake.awake(aihub.HERE): ran.append(1)
            self.assertIn('is not on this computer', wake.can_hold())
        self.assertEqual(ran, [1]); self.assertIn('may fall asleep', self.logged[-1])
        with patch.dict(os.environ, REFUSED='1'):
            self.assertIn('Access denied', wake.can_hold())
            with wake.awake(aihub.HERE): ran.append(2)
        self.assertEqual(ran, [1, 2]); self.assertEqual(wake.can_hold(), '')

    def test_which_commands_hold(self):
        class Args: rest = []; id = 'x'; ask = False; headless = True
        held = []
        with patch.object(wake, 'awake', lambda hub: held.append(1) or contextlib.nullcontext()), patch.object(aihub, 'prompt_tasks', lambda: type('T', (), dict(main=staticmethod(lambda hub, a: None)))), patch.object(aihub, 'receive_handoff', lambda *a: None):
            for rest, n in ((['run', '--id', 'x'], 1), (['job', '--id', 'x'], 1), (['run', '--id', 'x', '--ask'], 0), (['list'], 0), (['send', 'run'], 0)):
                held.clear(); Args.rest = rest; cli.cmd_task(aihub.HERE, Args); self.assertEqual(len(held), n, rest)
            held.clear(); cli.cmd_receive(aihub.HERE, Args); self.assertEqual(len(held), 1); Args.headless = False; cli.cmd_receive(aihub.HERE, Args); self.assertEqual(len(held), 1)


if __name__ == '__main__':
    unittest.main()
