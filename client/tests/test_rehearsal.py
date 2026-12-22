"""Client aihub-1.83.0 (hub 1.166.0): an installation rehearsed on this computer in a blank folder, changing nothing. Every connection that
would leave the computer is refused and listed, so an offline setup shows zero unexpected outbound calls."""
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


class RehearsalTests(unittest.TestCase):
    def setUp(self):
        self.rh = aihub.client_part('rehearsal')
        self.server = socket.socket(); self.server.bind(('127.0.0.1', 0)); self.server.listen(4); self.addCleanup(self.server.close)
        self.port = self.server.getsockname()[1]
        threading.Thread(target=lambda: [self.server.accept()[0].close() for _ in range(2)], daemon=True).start()
        self.real_docker = self.rh.docker_facts
        no_docker = patch.object(self.rh, 'docker_facts', return_value=dict(installed=False, daemon=False, permission=False, compose=False, why='Docker is not installed'))
        no_docker.start(); self.addCleanup(no_docker.stop)

    def local_only(self):
        with socket.create_connection(('127.0.0.1', self.port), timeout=2):
            pass
        return dict(gpus=[], services=[dict(kind='ollama', models=['tiny'])], cpus=4, memory_mb=8192)

    def leaks(self):
        self.local_only()
        try:
            socket.create_connection(('example.com', 443), timeout=2)
        except OSError:
            pass
        return dict(gpus=[], services=[])

    def test_offline_with_only_loopback_shows_no_outbound_call(self):
        real = socket.socket.connect
        made = []
        real_mkdtemp = tempfile.mkdtemp
        with patch.object(self.rh.tempfile, 'mkdtemp', side_effect=lambda **k: made.append(real_mkdtemp(**k)) or made[-1]):
            facts = self.rh.probe(None, offline=True, look=self.local_only)
        self.assertEqual(facts['outbound'], []); self.assertTrue(facts['blank_home']); self.assertFalse(os.path.exists(made[0]))   # the blank folder is gone
        self.assertIs(socket.socket.connect, real)   # the guard is off again
        self.assertIn('CPU-only', '\n'.join(self.rh.summary(facts)))

    def test_a_connection_that_would_leave_the_computer_is_refused_and_listed(self):
        facts = self.rh.probe(None, offline=True, look=self.leaks)
        self.assertEqual([(x['host'], x['allowed']) for x in facts['outbound']], [('example.com', False)])
        self.assertIn('Unexpected outbound connections: 1', '\n'.join(self.rh.summary(facts)))

    def test_the_task_answers_with_the_facts_line(self):
        with patch.object(self.rh, 'probe', return_value=dict(offline=True, blank_home=True, outbound=[], agents={'claude': True}, docker={}, gpus=[], services=[])):
            status, out = aihub.handle_task({'id': 't', 'kind': 'rehearse', 'name': 'offline', 'project': ''}, {'projects': {}})
        self.assertEqual(status, 'done')
        facts = json.loads(out.splitlines()[-1][len('Rehearsal: '):]); self.assertEqual(facts['agents'], {'claude': True})

    def test_docker_permission_is_told_apart_from_a_daemon_that_does_not_answer(self):
        with patch.object(self.rh.shutil, 'which', return_value='/usr/bin/docker'), \
             patch.object(self.rh, '_run', side_effect=[(1, 'permission denied while trying to connect to the Docker daemon socket'), (0, 'v2')]):
            got = self.real_docker()
        self.assertEqual((got['installed'], got['daemon'], got['permission'], got['compose']), (True, False, False, True)); self.assertIn('docker group', got['why'])
        with patch.object(self.rh.shutil, 'which', return_value=None):
            self.assertFalse(self.real_docker()['installed'])

    def test_the_command_fails_when_something_tried_to_leave(self):
        with patch.object(self.rh, 'probe', return_value=dict(offline=True, outbound=[dict(host='example.com', port=443, allowed=False)])), \
             patch('builtins.print'):
            self.assertEqual(self.rh.main(None, []), 1)
            self.assertEqual(self.rh.main(None, ['--bad']), 2)
