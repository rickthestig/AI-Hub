"""The provider list for Docker workers (hub 1.216.0, client aihub-1.89.0; hubstore/worker_providers.py, static/js/worker-providers.js,
client/aihubclient/worker_providers.py, deploy/opencode, docs/worker-providers.md): a hub that was in use keeps its four providers and
hands out what it always did; a new hub starts with none and names no vendor; an owner adds an OpenAI-compatible endpoint by its address,
its models and the NAME of its key file; the worker settings and the fallback chain pick from the list; a provider in use is not removed
until something else is picked; a worker's computer gets the listed providers only with a claim, and never a key."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import http.client, json, socket, subprocess, threading, unittest
from unittest import mock
from pathlib import Path
import store
from hubstore import worker_providers as wp, environments as env, worker_status, board, admins, opencode_setup as oc
from hubstore.policy import Forbidden
from hubweb import operations, portal_login
from hub_tests.teamwork_users_cases import single
from hub_tests.board_cases import _clear, _listen, _task, _t
__all__ = ['WorkerProviderListTests', 'WorkerProviderNewHubTests', 'WorkerProviderWorkTests', 'WorkerProviderGatewayTests', 'WorkerProviderPortalTests']
ROOT = Path(__file__).resolve().parents[1]
F, M, G, X, S, O = 'deeprelay/deepseek-v4.1-flash', 'vibe/mistral-large-4', 'vibe/glm-5.3', 'codex/default', 'claude/sonnet', 'claude/opus'
BIG, SMALL = 'acme-ai/big-model', 'acme-ai/vendor-small-7b'
KEY = 'sk-test-' + 'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6'


def reset():
    """The suite's hub again: one that was in use before the list, its four providers on and nothing else (every test shares one database)."""
    with store.connect() as c:
        c.execute('DELETE FROM worker_providers')
        c.execute('DELETE FROM meta WHERE key IN (?,?)', (wp.WP_META, wp.WP_SMALL_META))
        for t in ('dev_stack', 'dev_fallback', 'dev_fallback_steps', 'opencode_keys', 'opencode_key_pins'):
            c.execute(f'DELETE FROM {t}')
    wp.adopt_builtin()


def new_hub():
    with store.connect() as c:
        c.execute('DELETE FROM worker_providers')
        c.execute('INSERT OR REPLACE INTO meta(key,value) VALUES(?,?)', (wp.WP_META, json.dumps(dict(state='new', since=0))))


def acme(**change):
    args = dict(name='Acme AI', kind='openai', base_url='https://api.acme.example/v1/', key_name='ACME_API_KEY',
                models=['big-model', dict(upstream='vendor/small:7b', name='Small', context=32000)])
    args.update(change)
    return wp.worker_provider_save(**args)


def entry(view, id):
    return next(p for p in view['providers'] if p['id'] == id)


class _Base(unittest.TestCase):
    def setUp(self):
        single(); reset(); self.addCleanup(reset)
        self.old = env.environment_defaults()


class WorkerProviderListTests(_Base):
    def test_a_hub_that_was_in_use_keeps_its_four_providers_and_hands_out_what_it_always_did(self):
        view = wp.worker_providers_get()
        self.assertFalse(view['new_hub'])
        self.assertEqual([(p['id'], p['kind'], p['builtin'], p['enabled']) for p in view['providers']],
                         [('deeprelay', 'openai', True, True), ('mistral', 'bridge', True, True), ('codex', 'codex-plan', True, True), ('claude', 'claude-plan', True, True)])
        self.assertEqual([[m['id'] for m in p['models']] for p in view['providers']], [[F], [M, G], [X], [S, O]])
        self.assertEqual([p['name'] for p in view['providers']], [p['name'] for p in env.PROVIDERS])
        self.assertEqual(entry(view, 'deeprelay')['uses'], ['the fallback chain'])   # the chain it always had
        self.assertEqual([k['id'] for k in view['kinds'] if k['add']], ['openai'])   # one entry of each fixed kind is already there
        self.assertEqual((self.old['medium'], self.old['low'], self.old['fallback_steps']), ('receiver', '', [[F]]))
        self.assertEqual([p['id'] for p in self.old['fallback_catalog']], ['deeprelay', 'mistral', 'codex', 'claude'])
        with store.connect() as c:
            self.assertEqual(wp.provider_of(c), env.PROVIDER_OF)
            described = env.describe(c, 'no-such-project')
            self.assertEqual(described['fallback'], dict(on='provider', chains={M: [F], G: [F]}, steps=[[F]], providers=env.PROVIDER_OF))
            self.assertIs(wp.for_worker(c, described), described)   # nothing is added to a claim
            # what the board offers a worker computer: the models it reports, or the three an older client always ran
            self.assertEqual(wp.stack_offer(c, described, None), ([F, M, G], ''))
            self.assertEqual(wp.stack_offer(c, described, [X, F]), ([X, F], ''))
        for medium in ('receiver', M, G, X, S, O):
            self.assertEqual(env.environment_defaults_set(dict(self.old, medium=medium))['medium'], medium)
        with self.assertRaises(ValueError): env.environment_defaults_set(dict(self.old, medium=F))   # as before: never the medium model
        with self.assertRaises(ValueError): env.environment_defaults_set(dict(self.old, medium=['x']))
        # a portal page opened before the list sends no small model: it stays as it is
        env.environment_defaults_set(dict(self.old, low=G))
        self.assertEqual(env.environment_defaults_set({k: v for k, v in self.old.items() if k != 'low'})['low'], G)
        self.assertEqual(env.environment_defaults_set(self.old)['low'], '')

    def test_the_first_start_decides_once_between_a_hub_in_use_and_a_new_one(self):
        def decide(in_use):
            with store.connect() as c:
                c.execute('DELETE FROM worker_providers'); c.execute('DELETE FROM meta WHERE key=?', (wp.WP_META,))
                with mock.patch.object(wp, '_wp_in_use', lambda c: in_use):
                    state = wp._wp_decide(c)
                return state, [r['id'] for r in c.execute('SELECT id FROM worker_providers ORDER BY position')], wp.hub_is_new(c)
        self.assertEqual(decide(True), ('existing', ['deeprelay', 'mistral', 'codex', 'claude'], False))
        self.assertEqual(decide(False), ('new', [], True))
        with store.connect() as c:   # decided once: a new hub that now has keys and projects stays a new hub, with its own list
            self.assertTrue(wp._wp_in_use(c))
            self.assertEqual(wp._wp_decide(c), 'new')
            self.assertEqual(c.execute('SELECT count(*) FROM worker_providers').fetchone()[0], 0)
        with store.connect() as c:   # an owner who renamed or turned off a provider keeps that through another start
            c.execute('DELETE FROM meta WHERE key=?', (wp.WP_META,))
        wp.adopt_builtin()
        wp.worker_provider_save('Relay', id='deeprelay', enabled=True)
        wp.worker_provider_save('Claude Code (Claude plan)', id='claude', enabled=False)
        with store.connect() as c:
            wp._wp_seed(c)
        view = wp.worker_providers_get()
        self.assertEqual((entry(view, 'deeprelay')['name'], entry(view, 'claude')['enabled']), ('Relay', False))

    def test_only_owners_change_the_list_on_either_kind_of_hub(self):
        ops = ('worker_providers_get', 'worker_provider_save', 'worker_provider_remove')
        for op in ops:
            self.assertIn(op, operations.ADMIN)
            self.assertTrue(admins.admin_may('owner', op))
            for role in ('security', 'people', 'auditor'):
                self.assertFalse(admins.admin_may(role, op), (role, op))   # in no narrower admin role: deny by default
            self.assertNotIn(op, operations.OPS); self.assertNotIn(op, operations.DEVICE)   # never through a computer's or an agent's key
        self.assertIn('worker_providers_get', operations.UNAUDITED)
        self.assertNotIn('worker_provider_save', operations.UNAUDITED); self.assertNotIn('worker_provider_remove', operations.UNAUDITED)   # changes are in the audit log
        for actor in (dict(user='u', name='U', role='security'), dict(user='u', name='U', role='auditor')):
            with self.assertRaises(Forbidden): wp.worker_providers_get(_actor=actor)
            with self.assertRaises(Forbidden): acme(_actor=actor)
            with self.assertRaises(Forbidden): wp.worker_provider_remove('codex', _actor=actor)
        store.hub_mode_set('multi'); self.addCleanup(single)
        self.assertEqual(acme(_actor=dict(user='u', name='U', role='owner'))['saved'], 'acme-ai')   # a co-owner
        self.assertEqual(len(wp.worker_providers_get()['providers']), 5)   # the hub's own account
        single()
        self.assertEqual(len(wp.worker_providers_get()['providers']), 5)   # one person: theirs
        self.assertIn('worker_provider_models', operations.DEVICE)
        for key in ('', 'web'):
            with self.assertRaises(Forbidden): wp.worker_provider_models(key)

    def test_an_endpoint_is_added_by_its_address_models_and_key_file_name(self):
        view = acme()
        p = entry(view, 'acme-ai')
        self.assertEqual((view['saved'], p['kind'], p['builtin'], p['enabled'], p['base_url'], p['key_name']),
                         ('acme-ai', 'openai', False, True, 'https://api.acme.example/v1', 'ACME_API_KEY'))
        self.assertEqual(p['models'], [dict(id=BIG, name='big-model', upstream='big-model', context=128000, output=8192, reported=False),
                                       dict(id=SMALL, name='Small', upstream='vendor/small:7b', context=32000, output=8192, reported=False)])
        self.assertEqual(view['providers'][-1]['id'], 'acme-ai')   # after the four
        # the hub's rules for an address the owner gives
        for bad, why in (('http://api.acme.example/v1', 'https'), ('https://10.0.0.5/v1', 'private network'), ('https://models.lan/v1', 'own network'),
                         ('https://localhost:11434/v1', 'this computer itself'), ('https://127.0.0.1/v1', 'this computer itself'),
                         ('https://169.254.169.254/v1', 'link-local'), ('https://user:pw@api.acme.example/v1', 'user name or password'),
                         ('https://api.acme.example/v1?key=1', 'query'), ('https://api.acme.example/v1#x', 'fragment'),
                         ('https://api.acme.example/v1/chat/completions', 'chat/completions'), ('ftp://api.acme.example', 'https'), ('', 'https'),
                         ('https://api acme.example/v1', 'spaces')):
            with self.assertRaisesRegex(ValueError, why, msg=bad): acme(name='Other', base_url=bad)
        with self.assertRaisesRegex(ValueError, 'this computer itself'): acme(name='Other', base_url='http://localhost:11434/v1', allow_local=True)
        # a model server on the owner's own network, said so
        home = acme(name='Home models', base_url='http://192.168.1.5:11434/v1', allow_local=True, key_name='', models=['qwen2.5:7b'])
        p = entry(home, 'home-models')
        self.assertEqual((p['base_url'], p['allow_local'], p['key']['how'], p['models'][0]['id']), ('http://192.168.1.5:11434/v1', True, 'none', 'home-models/qwen2.5-7b'))
        # a key file is a NAME; a key itself, a plan sign-in or anything else is refused
        for bad in ('lower_case', KEY, 'HAS SPACE', 'CODEX_AUTH_JSON', 'CLAUDE_CODE_OAUTH_TOKEN', 7, None):
            with self.assertRaisesRegex(ValueError, 'key_name', msg=bad): acme(name='Other', key_name=bad)
        # models: the endpoint's ids, each once, within the limits
        for bad in ([], 'big', [''], ['has space'], ['a', 'a'], ['a/b', 'a:b'], [dict(name='x')], [dict(upstream='a', context=5)], [dict(upstream='a', output=True)],
                    [dict(upstream='a', name='x' * 61)], ['m%d' % n for n in range(wp.WP_MODELS_MAX + 1)], [7]):
            with self.assertRaisesRegex(ValueError, 'models', msg=bad): acme(name='Other', models=bad)
        # names: one each; an id never takes a name the workers already use for something else
        with self.assertRaisesRegex(ValueError, 'already has that name'): acme(name='acme ai')
        with self.assertRaisesRegex(ValueError, 'name'): acme(name='  ')
        with self.assertRaisesRegex(ValueError, 'name'): acme(name='x' * 61)
        for name, want in (('Codex', 'codex-2'), ('vibe', 'vibe-2'), ('DeepRelay 2', 'deeprelay-2'), ('9 Lives', 'p-9-lives'), ('Ünïcode & Co.', 'n-code-co')):
            self.assertEqual(acme(name=name)['saved'], want)
        with self.assertRaisesRegex(ValueError, 'kind'): acme(name='Other', kind='magic')
        with self.assertRaisesRegex(ValueError, 'No such provider'): acme(id='nope')
        with self.assertRaisesRegex(ValueError, 'keeps its kind'): acme(id='acme-ai', kind='bridge')
        with self.assertRaisesRegex(ValueError, 'true or false'): acme(name='Other', enabled='yes')
        # changing one: the id stays, so its models keep their names
        changed = entry(acme(id='acme-ai', name='Acme', kind='', base_url='https://eu.acme.example/api/v2', models=['big-model']), 'acme-ai')
        self.assertEqual((changed['name'], changed['base_url'], [m['id'] for m in changed['models']]), ('Acme', 'https://eu.acme.example/api/v2', [BIG]))
        with store.connect() as c:
            c.execute('DELETE FROM worker_providers WHERE id NOT IN (?,?,?,?,?)', ('deeprelay', 'mistral', 'codex', 'claude', 'acme-ai'))
        for n in range(wp.WP_MAX - 5): acme(name='Filler %d' % n)
        with self.assertRaisesRegex(ValueError, 'up to %d providers' % wp.WP_MAX): acme(name='One too many')

    def test_a_fixed_kind_has_one_entry_and_takes_only_a_name(self):
        with self.assertRaisesRegex(ValueError, 'already on the list'): wp.worker_provider_save('Second Codex', 'codex-plan')
        with self.assertRaisesRegex(ValueError, 'fixed models'): wp.worker_provider_save('Codex', id='codex', models=['gpt'])
        with self.assertRaisesRegex(ValueError, 'fixed models'): wp.worker_provider_save('Relay', id='deeprelay', base_url='https://relay.example/v1')
        wp.worker_provider_remove('codex'); wp.worker_provider_remove('mistral')
        view = wp.worker_providers_get()
        self.assertEqual([k['id'] for k in view['kinds'] if k['add']], ['openai', 'codex-plan', 'bridge'])
        back = wp.worker_provider_save('Codex on my plan', 'codex-plan')
        self.assertEqual((back['saved'], [m['id'] for m in entry(back, 'codex')['models']]), ('codex', [X]))
        self.assertEqual(wp.worker_provider_save('My bridge', 'bridge')['saved'], 'mistral')
        with store.connect() as c: self.assertEqual(wp.provider_of(c), env.PROVIDER_OF)

    def test_a_key_is_a_name_and_never_a_value_anywhere(self):
        self.assertTrue({'opencode_key_put', 'opencode_key_remove'} <= portal_login.STEPUP)   # the key itself still goes through the key files
        self.assertNotIn('value', wp.worker_provider_save.__code__.co_varnames[:wp.worker_provider_save.__code__.co_argcount])
        view = acme()
        key = entry(view, 'acme-ai')['key']
        self.assertEqual((key['how'], key['name'], key['on_hub']), ('key_file', 'ACME_API_KEY', False))
        self.assertIn('aihub.py secrets set ACME_API_KEY', key['text'])
        with mock.patch.object(store, 'mcp_try', lambda url, headers, timeout=0: (200, '')):
            store.opencode_key_put('ACME_API_KEY', KEY); store.opencode_key_put('CODEX_AUTH_JSON', '{"tokens": "' + KEY + '"}')
        view = wp.worker_providers_get()
        self.assertTrue(entry(view, 'acme-ai')['key']['on_hub']); self.assertTrue(entry(view, 'codex')['key']['on_hub'])
        self.assertFalse(entry(view, 'claude')['key']['on_hub'])
        self.assertEqual(view['key_files'], ['ACME_API_KEY', 'CODEX_AUTH_JSON'])
        k = store.tokens_create('provider worker ' + tag())['id']
        listed = wp.worker_provider_models(k)
        self.assertEqual(listed, dict(providers=[dict(id='acme-ai', key='ACME_API_KEY', on_hub=True, models=[BIG, SMALL])], client='aihub-1.89.0'))
        with mock.patch('hubstore.lookups._key_person', lambda c, key: 'someone'):   # a person's computer never gets hub key files
            self.assertFalse(wp.worker_provider_models(k)['providers'][0]['on_hub'])
        with store.connect() as c:
            handed = wp.for_worker(c, env.describe(c, 'no-such-project'))
            stored = [dict(r) for r in c.execute('SELECT * FROM worker_providers')]
            meta = [tuple(r) for r in c.execute('SELECT key,value FROM meta WHERE key LIKE ?', ('worker%',))]
        self.assertEqual(handed['providers'][0]['key'], 'ACME_API_KEY')
        for blob in (view, listed, handed, stored, meta, env.environment_defaults()):
            self.assertNotIn(KEY, json.dumps(blob, default=str))


class WorkerProviderNewHubTests(_Base):
    def setUp(self):
        super().setUp(); new_hub(); _clear(); self.addCleanup(_clear)

    def test_a_new_hub_starts_empty_and_names_no_vendor(self):
        view = wp.worker_providers_get()
        self.assertTrue(view['new_hub']); self.assertEqual(view['providers'], [])
        self.assertEqual([(k['id'], k['add']) for k in view['kinds']], [('openai', True), ('codex-plan', True), ('claude-plan', True), ('bridge', True)])
        policy = env.environment_defaults()
        self.assertEqual((policy['fallback_catalog'], policy['fallback_steps'], policy['medium'], policy['low']), ([], [], 'receiver', ''))
        # the other Docker settings still save; a model is refused until its provider is on the list
        self.assertEqual(env.environment_defaults_set(dict(policy, cpus=4))['cpus'], 4)
        for bad in (dict(medium=M), dict(low=F), dict(fallback_steps=[[F]])):
            with self.assertRaises(ValueError, msg=bad): env.environment_defaults_set(dict(policy, **bad))
        with store.connect() as c:
            described = env.describe(c, 'no-such-project')
            self.assertEqual(described['fallback'], dict(on='provider', chains={}, steps=[], providers={}))
            models, why = wp.stack_offer(c, described, [F, M, G])   # a computer set up for the old four: not used until the owner lists them
            self.assertEqual(models, []); self.assertIn('Add a model provider for Docker workers first', why)
            self.assertIs(wp.for_worker(c, described), described)
        # one provider added, no medium model picked yet: said plainly; then picked
        acme()
        with store.connect() as c:
            self.assertIn('Pick the medium model', wp.stack_offer(c, env.describe(c, 'x'), [BIG])[1])
        env.environment_defaults_set(dict(env.environment_defaults(), medium=BIG))
        with store.connect() as c:
            self.assertEqual(wp.stack_offer(c, env.describe(c, 'x'), [BIG, SMALL, F]), ([BIG, SMALL], ''))
        self.assertEqual(env.environment_defaults()['fallback_steps'], [])   # still nothing to fall back to: no default vendor

    def test_the_leader_and_the_ai_setup_assume_no_named_model_on_a_new_hub(self):
        with store.connect() as c:
            self.assertEqual((board._controller_default(c)['agent'], board._controller_default(c)['computer_model']), ('', ''))
        s = store.board_settings()
        for which in board.LEADERS:
            self.assertEqual((s[which]['backend'], s[which]['agent'], s[which]['computer_model']), ('none', '', ''))
        self.assertEqual(s['presets'][0], dict(name='An agent on a usually-on computer (no key on the hub)', backend='computer', computer=''))
        self.assertEqual(s['presets'][1:], board.PRESETS[1:])
        with self.assertRaisesRegex(ValueError, 'needs the agent'): store.board_settings_set(controller=dict(backend='computer'))
        store.board_settings_set(controller=dict(backend='computer', agent='codex', computer_model='gpt-example'))
        self.assertEqual(store.board_settings()['controller']['agent'], 'codex')   # a saved choice is kept as saved
        # the AI setup: a free model the computer reports, never one it does not have
        self.assertEqual(oc.setup_model_for([oc.SETUP_MODEL, 'opencode/other-free'], True), oc.SETUP_MODEL)
        self.assertEqual(oc.setup_model_for(['opencode/big', 'opencode/other-free'], True), 'opencode/other-free')
        self.assertEqual(oc.setup_model_for(['opencode/big'], True), '')
        k = store.tokens_create('setup computer ' + tag())['id']
        store.agent_models_report(k, {'opencode': {'name': 'OpenCode', 'models': ['opencode/big', 'acme/paid'], 'unattended': True}})
        got = next(x for x in store.opencode_config_get()['computers'] if x['id'] == k)
        self.assertEqual((got['free_model'], got['setup_model'], got['models']), (False, '', ['opencode/big', 'acme/paid']))
        with self.assertRaisesRegex(ValueError, 'reports no free OpenCode model'): store.opencode_setup_start('GitHub', computer=k)
        with self.assertRaisesRegex(ValueError, 'one of the OpenCode models that computer reports'): store.opencode_setup_start('GitHub', computer=k, model='opencode/elsewhere')
        run = store.opencode_setup_start('GitHub', computer=k, model='opencode/big')
        self.assertEqual((run['model'], run['free_model']), ('opencode/big', False))
        store.agent_models_report(k, {'opencode': {'name': 'OpenCode', 'models': ['opencode/big', 'opencode/some-free'], 'unattended': True}})
        run = store.opencode_setup_start('GitHub', computer=k)
        self.assertEqual((run['model'], run['free_model']), ('opencode/some-free', True))
        with store.connect() as c:
            self.assertEqual(c.execute('SELECT model FROM prompt_handoffs WHERE id=(SELECT handoff FROM opencode_setup_runs WHERE id=?)', (run['id'],)).fetchone()[0], 'opencode/some-free')

    def test_a_hub_from_before_keeps_its_leader_default_and_setup_model(self):
        reset()
        with store.connect() as c:
            self.assertEqual(board._controller_default(c), board.CONTROLLER)
        s = store.board_settings()
        self.assertEqual((s['controller']['agent'], s['controller']['computer_model'], s['presets']), ('opencode', 'deepseek flash free', board.PRESETS))
        self.assertEqual(oc.setup_model_for(['opencode/big'], False), oc.SETUP_MODEL)   # as it always asked
        self.assertEqual(oc.setup_model_for(['opencode/big', 'opencode/x-free'], False), 'opencode/x-free')


class WorkerProviderWorkTests(_Base):
    def test_models_and_the_fallback_chain_pick_from_the_list(self):
        acme()
        catalog = env.environment_defaults()['fallback_catalog']
        self.assertEqual([p['id'] for p in catalog], ['deeprelay', 'mistral', 'codex', 'claude', 'acme-ai'])
        self.assertEqual(catalog[0]['models'][0].get('medium'), False)   # the built-in small model is not a medium choice
        self.assertNotIn('medium', catalog[4]['models'][0])
        policy = env.environment_defaults_set(dict(self.old, medium=BIG, low=SMALL, fallback_on='any', fallback_steps=[[BIG], [X], [G, F]]))
        self.assertEqual((policy['medium'], policy['low'], policy['fallback_steps']), (BIG, SMALL, [[BIG], [X], [G, F]]))
        plan = env.fallback_plan(policy)
        self.assertEqual((plan['providers'][BIG], plan['providers'][SMALL], plan['providers'][G]), ('acme-ai', 'acme-ai', 'mistral'))
        self.assertEqual(plan['chains'], {F: [G], M: [F], G: [F]})   # for the oldest receivers: the models they know, as before
        for bad in ([[BIG], [SMALL]], [[BIG, X], [S]], [['acme-ai/unknown']], [[F], [M], [X], [S], [BIG], [G]]):
            with self.assertRaises(ValueError, msg=bad): env.environment_defaults_set(dict(policy, fallback_steps=bad))
        self.assertEqual(env.environment_defaults_set(dict(policy, fallback_steps=[[F], [M], [X], [S], [BIG, SMALL]]))['fallback_steps'][-1], [BIG, SMALL])   # five providers, five steps
        for bad in (dict(medium='acme-ai/unknown'), dict(low='acme-ai/unknown'), dict(low=7)):
            with self.assertRaises(ValueError, msg=bad): env.environment_defaults_set(dict(policy, **bad))
        self.assertEqual(env.environment_defaults_set(dict(policy, low=F))['low'], F)

    def test_a_provider_in_use_is_not_turned_off_or_removed_until_something_else_is_picked(self):
        acme()
        env.environment_defaults_set(dict(self.old, medium=BIG, low=SMALL, fallback_steps=[[BIG], [X], [G, F]]))
        self.assertEqual(entry(wp.worker_providers_get(), 'acme-ai')['uses'], ['the medium model', 'the small model', 'the fallback chain'])
        with self.assertRaisesRegex(ValueError, 'Acme AI is in use: it is the medium model, the small model and the fallback chain'): wp.worker_provider_remove('acme-ai')
        with self.assertRaisesRegex(ValueError, 'in use and cannot be turned off'): acme(id='acme-ai', kind='', enabled=False)
        with self.assertRaisesRegex(ValueError, 'a model it would lose is picked'): acme(id='acme-ai', kind='', models=['big-model'])   # the small model would go
        acme(id='acme-ai', kind='', models=['big-model', 'vendor/small:7b', 'third'])   # adding one is fine
        for bad in (BIG, 'nope/model', ''):
            with self.assertRaises(ValueError, msg=bad): wp.worker_provider_remove('acme-ai', replace_with=bad)
        with self.assertRaisesRegex(ValueError, 'Mistral \\(Vibe Bridge\\) is in use: it is the fallback chain'): wp.worker_provider_remove('mistral')
        with self.assertRaisesRegex(ValueError, 'in use and cannot be turned off'): wp.worker_provider_save('DeepRelay', id='deeprelay', enabled=False)
        # a board worker that names one of its models stops it, whatever is offered instead
        _clear(); self.addCleanup(_clear)
        k = store.tokens_create('provider roster ' + tag())['id']
        worker = store.board_agent_set(k, 'worker', agent='opencode', model='acme big', label='Night shift')['id']
        with self.assertRaisesRegex(ValueError, 'the board worker "Night shift".*Change that board worker first'): wp.worker_provider_remove('acme-ai', replace_with=S)
        store.board_agent_remove(worker)
        # say what to use instead: the settings move, the chain loses its steps, the provider goes
        view = wp.worker_provider_remove('acme-ai', replace_with=S)
        self.assertEqual((view['removed'], [p['id'] for p in view['providers']]), ('acme-ai', ['deeprelay', 'mistral', 'codex', 'claude']))
        policy = env.environment_defaults()
        self.assertEqual((policy['medium'], policy['low'], policy['fallback_steps']), (S, S, [[X], [G, F]]))
        with self.assertRaisesRegex(ValueError, 'No such provider'): wp.worker_provider_remove('acme-ai')
        # one that nothing uses goes at once, and so does one that is off
        wp.worker_provider_remove('codex', replace_with=O)
        self.assertEqual(env.environment_defaults()['fallback_steps'], [[G, F]])
        env.environment_defaults_set(dict(env.environment_defaults(), medium='receiver', low='', fallback_steps=[]))
        wp.worker_provider_save('DeepRelay', id='deeprelay', enabled=False)
        self.assertEqual(wp.worker_provider_remove('deeprelay')['removed'], 'deeprelay')
        with store.connect() as c: self.assertEqual(sorted(set(wp.provider_of(c).values())), ['claude', 'mistral'])

    def test_a_worker_computer_reports_listed_models_and_gets_the_provider_with_its_claim(self):
        acme()
        report = dict(ready=True, reason='ready', profiles=['python'], cpus=4, memory_mb=4096, load=None, opencode_stack=True, required_review=True)
        self.assertEqual(worker_status._validated(dict(report, models=[BIG, F, 'evil/model', 7]))['models'], [F])   # not listed here: dropped, as before
        self.assertEqual(worker_status._validated(dict(report, models=[BIG, F, 'evil/model']), [BIG, SMALL])['models'], [BIG, F])
        _clear(); self.addCleanup(_clear)
        self.addCleanup(env.environment_defaults_set, self.old)
        env.environment_defaults_set(dict(self.old, enabled=True, profile='python', controller=True, medium=BIG, fallback_steps=[[X]]))
        project = store.create_project('Listed provider ' + tag())['id']
        new, older = (store.tokens_create(f'{n} {tag()}')['id'] for n in ('Updated worker', 'Older worker'))
        with store.connect() as c:
            c.execute('DELETE FROM routing_seen WHERE device NOT IN (?,?)', (new, older)); c.execute('DELETE FROM worker_status')
        _listen(new, older)
        store.board_settings_set(review='off', any_agent=False)
        for key in (new, older): store.board_agent_set(key, 'worker', 'opencode')
        store.prompt_handoffs_poll(older, capabilities=dict(report, models=[F, G]))   # a client that does not know the list
        tid = store.board_task_add('Use the listed model', project_id=project, kind='task')['id']
        store.board_tick()
        self.assertFalse(_t(tid)['handoff'])   # nobody can run the picked medium model yet: the task waits and says why
        self.assertIn('needs client aihub-1.89.0', json.dumps(_t(tid)))
        store.prompt_handoffs_poll(new, capabilities=dict(report, models=[BIG, SMALL, X]))
        with store.connect() as c:
            self.assertEqual(json.loads(c.execute('SELECT report FROM worker_status WHERE device=?', (new,)).fetchone()[0])['models'], [BIG, SMALL, X])
        store.board_tick()
        hid = _t(tid)['handoff']
        self.assertTrue(hid)
        self.assertNotIn(hid, [w['id'] for w in store.prompt_handoffs_poll(older)['waiting']])   # never offered to the older computer
        self.assertIn(hid, [w['id'] for w in store.prompt_handoffs_poll(new)['waiting']])
        with store.connect() as c:   # and it could not take it by hand either
            c.execute("UPDATE prompt_handoffs SET to_device=? WHERE id=?", (older, hid))
        with self.assertRaisesRegex(ValueError, 'needs client aihub-1.89.0'): store.prompt_handoff_claim(older, hid, development=True)
        with store.connect() as c:
            c.execute("UPDATE prompt_handoffs SET to_device=?,status='pending',claimed_by='' WHERE id=?", (new, hid))
        task = store.prompt_handoff_claim(new, hid, development=True)
        e = task['environment']
        self.assertEqual((e['medium'], e['low'], e['fallback']['steps'], e['fallback']['providers'][BIG]), (BIG, '', [[X]], 'acme-ai'))
        self.assertEqual(e['providers'], [dict(id='acme-ai', name='Acme AI', kind='openai', base_url='https://api.acme.example/v1', allow_local=False, key='ACME_API_KEY',
                                               models=[dict(id=BIG, name='big-model', upstream='big-model', context=128000, output=8192),
                                                       dict(id=SMALL, name='Small', upstream='vendor/small:7b', context=32000, output=8192)])])
        # what anyone who reads the project sees names no address and no key file
        seen = store.get_project(project, history=False)['environment']
        self.assertNotIn('providers', seen); self.assertNotIn('acme.example', json.dumps(seen)); self.assertNotIn('ACME_API_KEY', json.dumps(seen))
        # the worker's computer then asks for the key file by name, for the work it holds: the hub's existing rule
        with mock.patch.object(store, 'mcp_try', lambda url, headers, timeout=0: (200, '')):
            store.opencode_key_put('ACME_API_KEY', KEY)
        self.assertEqual(store.opencode_key_fetch(new, hid, ['ACME_API_KEY'])['keys']['ACME_API_KEY']['value'], KEY)
        with self.assertRaises(Forbidden): store.opencode_key_fetch(older, hid, ['ACME_API_KEY'])

    def test_the_stack_files_the_hub_carries_take_a_listed_provider(self):
        stack = ROOT / 'deploy' / 'opencode'
        compose, start = (stack / 'compose.yaml').read_text(), (stack / 'start.mjs').read_text()
        for line in ('PROVIDER_BASE_URL: "${AIHUB_WORKER_PROVIDER_URL:-}"', 'PROVIDER_ALLOW_LOCAL: "${AIHUB_WORKER_PROVIDER_LOCAL:-}"',
                     'UPSTREAM_MODEL: "${AIHUB_WORKER_UPSTREAM:-}"', 'MODEL_CONTEXT: "${AIHUB_WORKER_CONTEXT:-}"', 'MODEL_OUTPUT: "${AIHUB_WORKER_OUTPUT:-}"'):
            self.assertIn(line, compose)
        self.assertEqual(compose.count('UPSTREAM_MODEL: "${AIHUB_WORKER_UPSTREAM:-}"'), 2)   # the gateway and the worker
        self.assertIn("process.env.UPSTREAM_MODEL", start)
        from hubstore import opencode_config_test as oct
        self.assertEqual(oct.worker_models(), (F, M, G))   # the three it always knew are still read from start.mjs
        self.assertIn('worker_providers.py', {p.name for p in (ROOT / 'client' / 'aihubclient').glob('*.py')})
        self.assertRegex((ROOT / 'client' / 'aihub.py').read_text(encoding='utf-8'), r"(?m)^CLIENT='aihub-1\.(89|9\d|\d{3,})\.\d+'")   # 1.89.0 or newer


class WorkerProviderGatewayTests(unittest.TestCase):
    """deploy/opencode/gateway.py with a listed provider, against a stand-in connection (no network)."""
    def setUp(self):
        from deploy.opencode import gateway
        self.gw = gateway

    def test_a_listed_address_is_https_unless_it_is_on_the_owners_network(self):
        gw = self.gw
        url = gw.listed_endpoint('https://api.acme.example/api/v2')
        self.assertEqual((url.scheme, url.hostname, url.path), ('https', 'api.acme.example', '/api/v2'))
        for bad in ('http://api.acme.example/v1', 'https://user:pw@api.acme.example/v1', 'https://api.acme.example/v1?x=1', 'https://api.acme.example/v1#f',
                    'https:///v1', 'embedded', '', 'https://api.acme.example/v1 x'):
            with self.assertRaises(ValueError, msg=bad): gw.listed_endpoint(bad)
        self.assertEqual(gw.listed_endpoint('http://models.lan:11434/v1', True).port, 11434)
        with gw.ThreadingHTTPServer(('127.0.0.1', 0), gw.Gateway) as srv:
            for model, upstream, key in (('vibe/glm-5.3', 'x', 'k'), ('codex/default', 'x', 'k'), ('claude/opus', 'x', 'k'), ('Acme/big', 'x', 'k'),
                                         ('acme', 'x', 'k'), ('acme/big', 'bad id', 'k'), ('acme/big', '', 'k'), ('acme/big', 'x', ''), ('acme/big', 'x', 'two words')):
                with self.assertRaises(ValueError, msg=(model, upstream, key)):
                    gw.configure_listed(srv, model, upstream, 'https://api.acme.example/v1', 'x' * 40, key)
            with self.assertRaises(ValueError): gw.configure_listed(srv, 'acme/big', 'big', 'https://api.acme.example/v1', 'short', 'k')
            with self.assertRaises(ValueError): gw.configure_listed(srv, 'acme/big', 'big', 'https://api.acme.example/v1', 'x' * 40, 'k', limit=0)

    def request(self, srv, route, model, secret):
        client = http.client.HTTPConnection(*srv.server_address, timeout=5)
        client.request('POST', route, json.dumps(dict(model=model, messages=[])), {'Authorization': 'Bearer ' + secret})
        r = client.getresponse(); out = (r.status, r.read()); client.close()
        return out

    def test_requests_go_to_the_listed_address_with_the_endpoints_model_id(self):
        gw = self.gw
        with gw.ThreadingHTTPServer(('127.0.0.1', 0), gw.Gateway) as srv:
            token = 'x' * 40
            gw.configure_listed(srv, 'acme/vendor-small-7b', 'vendor/small:7b', 'https://api.acme.example/api/v2/', token, 'provider-key', limit=2)
            self.assertEqual((srv.route, srv.path, srv.public_only), ('/acme/v1/chat/completions', '/api/v2/chat/completions', True))
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with mock.patch.object(gw.http.client, 'HTTPSConnection') as conn, mock.patch.object(gw, 'public_address', return_value='203.0.113.9') as public:
                    response = conn.return_value.getresponse.return_value
                    response.status = 200; response.headers.get_content_type.return_value = 'application/json'; response.read1.side_effect = [b'{"ok":true}', b'']
                    self.assertEqual(self.request(srv, srv.route, 'vendor/small:7b', 'wrong')[0], 401)
                    self.assertEqual(self.request(srv, '/vibe/v1/chat/completions', 'vendor/small:7b', token)[0], 404)
                    self.assertEqual(self.request(srv, srv.route, 'another-model', token)[0], 403)
                    conn.assert_not_called()
                    self.assertEqual(self.request(srv, srv.route, 'vendor/small:7b', token), (200, b'{"ok":true}'))
                    public.assert_called_once_with('api.acme.example')
                    conn.assert_called_once_with('api.acme.example', None, timeout=150)
                    method, path, body, headers = conn.return_value.request.call_args.args
                    self.assertEqual((method, path, json.loads(body)['model'], headers['Authorization']), ('POST', '/api/v2/chat/completions', 'vendor/small:7b', 'Bearer provider-key'))
                    # a name that resolves to a private address is not called, and the receiver reads it as the provider's trouble
                    public.return_value = None; conn.reset_mock()
                    with mock.patch('builtins.print') as said:
                        self.assertEqual(self.request(srv, srv.route, 'vendor/small:7b', token)[0], 502)
                    conn.assert_not_called()
                    self.assertIn(mock.call('HUB_GATEWAY transport', flush=True), said.call_args_list)
                    self.assertEqual(self.request(srv, srv.route, 'vendor/small:7b', token)[0], 403)   # the attempt's request limit
            finally:
                srv.shutdown()

    def test_a_model_server_on_the_owners_network_may_be_plain_http(self):
        gw = self.gw
        with gw.ThreadingHTTPServer(('127.0.0.1', 0), gw.Gateway) as srv:
            token = 'x' * 40
            gw.configure_listed(srv, 'home/qwen2.5-7b', 'qwen2.5:7b', 'http://192.168.1.5:11434/v1', token, 'none', allow_local=True)
            self.assertFalse(srv.public_only)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            try:
                with mock.patch.object(gw.http.client, 'HTTPConnection') as conn, mock.patch.object(gw, 'public_address') as public:
                    response = conn.return_value.getresponse.return_value
                    response.status = 200; response.headers.get_content_type.return_value = 'text/event-stream'; response.read1.side_effect = [b'data: x\n\n', b'']
                    client = socket.create_connection(srv.server_address, timeout=5)   # a plain socket: http.client's own class is the stand-in here
                    body = json.dumps(dict(model='qwen2.5:7b')).encode()
                    client.sendall(b'POST /home/v1/chat/completions HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer ' + token.encode() + b'\r\nContent-Length: ' + str(len(body)).encode() + b'\r\nConnection: close\r\n\r\n' + body)
                    answer = b''
                    while chunk := client.recv(65536): answer += chunk
                    client.close()
                    self.assertTrue(answer.startswith(b'HTTP/1.0 200') or answer.startswith(b'HTTP/1.1 200'), answer[:40])
                    conn.assert_called_once_with('192.168.1.5', 11434, timeout=150)
                    public.assert_not_called()
                    self.assertEqual(conn.return_value.request.call_args.args[1], '/v1/chat/completions')
            finally:
                srv.shutdown()

    def test_the_built_in_routes_are_untouched(self):
        gw = self.gw
        with gw.ThreadingHTTPServer(('127.0.0.1', 0), gw.Gateway) as srv:
            gw.configure(srv, 'vibe/glm-5.3', 'https://example.invalid/v1', 'x' * 40, 'test-only')
            self.assertEqual((srv.route, srv.model, srv.upstream_model), ('/vibe/v1/chat/completions', 'zai-glm-5-3', 'zai-glm-5-3'))
            self.assertFalse(hasattr(srv, 'path')); self.assertFalse(hasattr(srv, 'public_only'))   # the fixed path, and no address check added


@unittest.skipUnless(__import__('shutil').which('node'), 'node is not installed')   # the deploy gate's container has no node (fix after revision 970)
class WorkerProviderPortalTests(unittest.TestCase):
    def test_the_list_editor(self):
        """portal_tests/worker_providers_test.js: the worker settings pick from the list, a new hub's empty state, adding, renaming, turning
        off and removing a provider, and no key value anywhere."""
        for name in ('worker_providers_test.js', 'private_names_test.js'):
            test = ROOT / 'portal_tests' / name
            if not test.exists(): self.skipTest(f'portal_tests/{name} is not in this copy')
            r = subprocess.run(['node', str(test)], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_the_page_loads_the_script_and_the_settings_use_it(self):
        page = (ROOT / 'static' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<script src="static/js/opencode-config.js" defer></script><script src="static/js/worker-providers.js" defer></script>', page)
        settings = (ROOT / 'static' / 'js' / 'settings-page.js').read_text(encoding='utf-8')
        for want in ("workerEnvChoices(policy,fields,providerNote)", "workerProvidersBuild()", "workerProvidersLoad()", "option('low','Small model'"):
            self.assertIn(want, settings)
        for gone in ('Small tasks use DeepSeek Flash', "['vibe/mistral-large-4','Mistral Large 4']", 'both come through Vibe Bridge'):
            self.assertNotIn(gone, settings)   # audit A1: no fixed vendor list in the worker settings
        script = (ROOT / 'static' / 'js' / 'worker-providers.js').read_text(encoding='utf-8')
        self.assertNotIn('innerHTML', script); self.assertNotIn('style=', script)
        self.assertIn('/* ---- Model providers for Docker workers (hub 1.216.0) ---- */', (ROOT / 'static' / 'style.css').read_text(encoding='utf-8'))
        setup = (ROOT / 'static' / 'js' / 'opencode-config.js').read_text(encoding='utf-8')
        self.assertNotIn('free DeepSeek', setup); self.assertNotIn('DeepSeek model', setup)   # audit A3
