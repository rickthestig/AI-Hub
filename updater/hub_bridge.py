"""Talk to the running hub about updates, so its owner sees them in the portal (Settings, Updates) and decides there.

The updater runs on the computer that runs the hub and reaches it through Docker Compose: `compose exec -T hub python
update_bridge.py <verb>`, JSON in and out. It sends what it found and did (report), and asks what the hub's owner chose
(state): how often to check, whether to install by itself, an update approved in the portal, and answers to conflicts.
The hub never chooses where updates come from: the repository, branch and source stay in update.json on this computer.
A hub too old to have update_bridge.py, a stopped hub, or "hub_bridge": false simply means no answer; nothing fails."""
import json

VERBS = ('state', 'report')


class HubBridge:
    def __init__(self, stack, cfg):
        self.stack, self.on = stack, bool(cfg.get('hub_bridge', True))

    def call(self, verb, payload=None):
        """The hub's JSON answer, or None when it cannot answer."""
        if not self.on or verb not in VERBS:
            return None
        code, out, _ = self.stack.exec_hub(['python', 'update_bridge.py', verb], json.dumps(payload or {}))
        if code:
            return None
        for line in reversed(out.strip().splitlines()):
            try:
                answer = json.loads(line)
            except ValueError:
                continue
            return answer if isinstance(answer, dict) and answer.get('ok') else None
        return None

    def state(self):
        return self.call('state')

    def report(self, event, **facts):
        """Tell the hub what happened (checked, conflicts, installing, installed, rolled_back, rollback_failed,
        rolled_back_by_hand); returns its answer (the state after it took the report) or None."""
        return self.call('report', dict(facts, event=event))
