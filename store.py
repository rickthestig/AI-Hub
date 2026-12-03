"""AI Hub storage API. The code lives in the hubstore package, one module per area (map: hubstore/__init__.py).

This file re-exports every hubstore name, so `import store` keeps working for server.py, the tools and the tests.
Assigning a name here (the tests do `store.MAX_FILE = 1` or `patch.object(store, 'health', ...)`) rebinds it in
every hubstore module that uses it, so the change takes effect exactly as it did when the store was one file.
"""
import importlib
import sys
import types

# Loaded by name so no module object lands here: hubstore.alerts must not hide the alerts() function.
MODULES=tuple(importlib.import_module('hubstore.'+_area) for _area in (
    'settings', 'db', 'formats', 'lookups', 'identity', 'policy', 'inbox', 'search', 'blobs', 'parts', 'projects', 'redact', 'deploys', 'tasks', 'holders', 'save_hooks', 'teamwork', 'revisions',
    'textpatch', 'patches', 'chunks', 'file_versions', 'memory', 'users', 'access', 'backups', 'offsite_targets', 'offsite', 'offsite_pull', 'alerts', 'status', 'modes', 'tokens', 'activity', 'computers', 'agent_status',
    'handoffs', 'prompt_handoffs', 'task_routing', 'task_inbox', 'routines', 'skill_tags', 'skills', 'briefing', 'skill_subs',
    'project_state', 'webpush', 'notify', 'notify_send', 'notify_events', 'locks', 'scratch'))

for _module in MODULES:
    for _name, _value in vars(_module).items():
        if not _name.startswith('__') and not isinstance(_value, types.ModuleType):
            globals().setdefault(_name, _value)


class _Store(types.ModuleType):
    def __setattr__(self, name, value):
        for module in MODULES:
            if name in vars(module):
                setattr(module, name, value)
        super().__setattr__(name, value)


sys.modules[__name__].__class__ = _Store
