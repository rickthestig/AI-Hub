"""AI Hub test suite. Run: python -m unittest discover -s . -p test_hub.py   (what the deploy gate runs)

The tests live in hub_tests/, one module per area. This file imports every test class into its own namespace, which is
where unittest looks, so the one -p test_hub.py pattern still finds them all. hub_tests.fixtures comes first: it points
AI_DATA, the client config and the web token at a temporary folder before anything imports the store.
"""
import unittest

from hub_tests.fixtures import *  # noqa: F401,F403
from hub_tests.store_cases import *  # noqa: F401,F403
from hub_tests.server_cases import *  # noqa: F401,F403
from hub_tests.end_to_end_cases import *  # noqa: F401,F403
from hub_tests.device_cases import *  # noqa: F401,F403
from hub_tests.skill_fixtures import *  # noqa: F401,F403
from hub_tests.skill_cases import *  # noqa: F401,F403
from hub_tests.skill_import_cases import *  # noqa: F401,F403
from hub_tests.history_cases import *  # noqa: F401,F403
from hub_tests.lifecycle_cases import *  # noqa: F401,F403
from hub_tests.handoff_cases import *  # noqa: F401,F403
from hub_tests.server_feature_cases import *  # noqa: F401,F403
from hub_tests.access_cases import *  # noqa: F401,F403
from hub_tests.sync_cases import *  # noqa: F401,F403
from hub_tests.ops_cases import *  # noqa: F401,F403
from hub_tests.storage_cases import *  # noqa: F401,F403
from hub_tests.memory_cases import *  # noqa: F401,F403
from hub_tests.portal_cases import *  # noqa: F401,F403
from hub_tests.oauth_cases import *  # noqa: F401,F403
from hub_tests.first_run_cases import *  # noqa: F401,F403
from hub_tests.look_cases import *  # noqa: F401,F403
from hub_tests.device_signin_cases import *  # noqa: F401,F403
from hub_tests.device_signin_client_cases import *  # noqa: F401,F403
from hub_tests.host_cases import *  # noqa: F401,F403

# These classes' tests run on EndToEnd's one live server: their methods are copied onto it, in this order.
for _mixin in (AgentTests, SkillMcpTests, NewBackendCompat, AccessMcpTests, SyncMergeTests, MemoryMcpTests):  # noqa: F405
    for _n, _f in list(vars(_mixin).items()):
        if callable(_f) and not _n.startswith('__'): setattr(EndToEnd, _n, _f)  # noqa: F405

if __name__ == '__main__': unittest.main()
