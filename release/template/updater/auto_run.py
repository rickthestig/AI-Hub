"""`python update.py auto`: one pass for a timer (systemd, cron or Task Scheduler; UPDATING.md), every 15 minutes or so.

It asks the hub what its owner chose (Settings, Updates in the portal) and does only what is due:
- a check, when the owner asked for one (Check now) or the last one is older than the check interval;
- an install, when the hub has an approved update for exactly what GitHub has now: on a one-person hub the owner's
  Install press or "install by itself", on a multi-user hub a yes in the approvals inbox. A multi-user hub's install
  window is kept. Without an answer from the hub, it installs only with "auto_install": true in update.json.
Every result goes back to the hub, so the portal shows it."""
import json
import os
import time

from . import snapshot
from .flows import AVAILABLE, UP_TO_DATE, Updater, _source, apply, target_view

MARKS = 'auto.json'


def _marks(root):
    path = snapshot.home(root) / MARKS
    try:
        found = json.loads(path.read_text(encoding='utf-8'))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _mark(root, **values):
    home = snapshot.home(root)
    home.mkdir(parents=True, exist_ok=True)
    temp = home / (MARKS + '.tmp')
    temp.write_text(json.dumps(dict(_marks(root), **values)), encoding='utf-8')
    os.replace(temp, home / MARKS)


def in_window(settings, now=None):
    """Whether this hour (the computer's own clock) is inside the hub's install window; no window is always."""
    start, end = settings.get('window_start'), settings.get('window_end')
    if not isinstance(start, int) or not isinstance(end, int) or start == end:
        return True
    hour = (now or time.localtime()).tm_hour
    return start <= hour < end if start < end else hour >= start or hour < end


def auto(root, cfg, say=print, **hooks):
    up = Updater(root, cfg, say, **hooks)
    hub = up.hub.state()
    settings = (hub or {}).get('settings') or {}
    hours = settings.get('check_hours', cfg['check_hours'])
    last = _marks(root).get('last_check', 0)
    approved = (hub or {}).get('approved') if cfg['hub_installs'] else None
    due = bool(hub and hub.get('check_now')) or bool(approved) or (bool(hours) and time.time() - last >= hours * 3600)
    if not due:
        say('Nothing is due.')
        return UP_TO_DATE
    installed, target, newer = up.check()
    _mark(root, last_check=time.time())
    answer = up.hub.report('checked', installed=installed, target=target_view(target), available=newer, source=_source(up))
    if not newer:
        say('No newer version is published.')
        return UP_TO_DATE
    if answer is not None:
        hub, approved = answer, answer.get('approved') if cfg['hub_installs'] else None
        settings = answer.get('settings') or settings
    key = target_view(target)['key']
    if approved and approved.get('target') == key:
        if not in_window(settings):
            say(f"{target['name']} is approved; it installs inside the hub's install window "
                f"({settings['window_start']}:00 to {settings['window_end']}:00).")
            return AVAILABLE
        return apply(root, cfg, say, prefer=approved.get('prefer') or '', choices=approved.get('choices') or {},
                     request=approved.get('id') or '', expect=key, **hooks)
    if hub is None and cfg['auto_install']:
        return apply(root, cfg, say, expect=key, **hooks)
    say(f"{target['name']} is available; it waits for a yes"
        + (' in the portal (Settings, Updates).' if hub is not None else ': python update.py apply'))
    return AVAILABLE
