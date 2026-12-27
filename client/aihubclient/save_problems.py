"""End-of-turn saves that did not work (client aihub-1.90.0, hub 1.230.0): said, kept and tried again.

The hook an agent runs when its turn ends saves the project folder. When that save failed (the hub away, another save in the folder, a damaged
file) nothing said so: the portal showed the agent as stopped, its work done. Now:
- the folder keeps what went wrong in .aihub/save-problem.json (never uploaded), written before the save starts, so a save that was cut off
  half way counts too;
- the hub hears it with the agent's status (agent_status_report save_problem=..., an older hub is sent the report without it), and Agents now
  shows it until a later save works;
- the receiver tries again: a minute after the failure, then less and less often (WAITS). It runs exactly what the hook runs (push_merging, as
  the same agent), so it never does more to local edits than the hook does, and it waits while an agent is at work in that folder.
A save that worked but had to leave a file out (too large, unreadable) is said too, and not tried again.
"""
import contextlib
import json
import re
import time
from pathlib import Path

FILE = 'save-problem.json'
WAITS = (60, 120, 300, 900, 1800, 3600)   # seconds between tries; after GIVE_WAY days once a day
GIVE_WAY = 3
WORKING = 12 * 3600    # an agent said to be at work in the folder longer ago than this was closed without a word
TEXT = 300


def _path(root):
    return Path(root) / '.aihub' / FILE


def read(hub, root):
    try:
        rec = hub.load(_path(root))
    except (OSError, ValueError):
        return None
    return rec if isinstance(rec, dict) and rec.get('state') in ('saving', 'failed', 'left_out') else None


def why(root, error):
    """The reason in one line, with no path of this computer in it."""
    text = str(error) or type(error).__name__
    if isinstance(error, (json.JSONDecodeError, KeyError)):
        text = "a file in this folder's .aihub is damaged (" + text + ')'
    for path in dict.fromkeys((str(root), str(Path.home()))):
        if path != Path(path).anchor:   # a service or a container may have / as its home: taking that out would take every slash
            text = text.replace(path + '/', '').replace(path + '\\', '').replace(path, '')
    return re.sub(r'\s+', ' ', text).strip()[:TEXT]


def _tell(hub, root, rec, text):
    """Tell the hub, for every session whose save this was. True once it heard (an older hub hears a plain status)."""
    try:
        project = hub.load(Path(root) / '.aihub' / 'state.json')['project']
    except (OSError, ValueError, KeyError, TypeError):
        project = ''   # .aihub/state.json itself is damaged: the folder's name still says which one
    try:
        seen = hub.load(Path(root) / '.aihub' / 'agent-status.json')
    except (OSError, ValueError):
        seen = {}
    try:
        for agent, session in rec.get('sessions') or []:
            state = seen.get(f'{agent}:{session}') if isinstance(seen, dict) else None
            hub.api_opt('agent_status_report', {'save_problem': text}, _retries=False, _timeout=5, agent=agent,
                        state=state if state in ('working', 'asking') else 'stopped', session=session, project_id=project, folder=Path(root).name, task='')
        return True
    except Exception as e:
        code = getattr(e.__cause__, 'code', None) or 0
        return 400 <= code < 500 and code not in (401, 408, 429)   # a hub that refuses the report is not asked again at every look


def _write(hub, root, rec):
    with contextlib.suppress(OSError):
        hub.save(_path(root), rec)


def worked(hub, root, session=None):
    """After a save that worked: the problem is over, or only a file was left out."""
    # an unreadable folder is said by push where something was ever saved from it, and not here: it is often a database's own
    rec, left = read(hub, root), {n: w for n, w in (getattr(hub, 'SAVE_LEFT_OUT', None) or {}).items() if not n.endswith('/')}
    if left:
        names = [f'{n} ({w})' for n, w in list(left.items())[:3]] + ([f'and {len(left) - 3} more'] if len(left) > 3 else [])
        text = ('Saved, but without ' + ', '.join(names))[:TEXT]
        sessions = _sessions(rec, session)
        old = (rec.get('before') if rec.get('state') == 'saving' else rec) if rec else None
        if sessions:
            new = dict(state='left_out', why=text, at=time.time(), sessions=sessions)
            same = bool(old and old.get('state') == 'left_out' and old.get('why') == text and old.get('told') and old.get('sessions') == sessions)
            _write(hub, root, dict(new, told=same or _tell(hub, root, new, text)))
        return
    if not rec:
        return
    if rec['state'] == 'saving' and not rec.get('before'):   # the usual case: this save, begun a moment ago, and nothing was wrong before
        with contextlib.suppress(OSError):
            _path(root).unlink()
        return
    if _tell(hub, root, rec, ''):
        with contextlib.suppress(OSError):
            _path(root).unlink()
    else:
        _write(hub, root, dict(rec, state='left_out', why='', told=False, args=[]))   # the hub is told with the receiver's next look


def _sessions(rec, session):
    out = [list(s) for s in (rec or {}).get('sessions') or [] if isinstance(s, (list, tuple)) and len(s) == 2]
    if session and list(session) not in out:
        out.append(list(session))
    return out[-10:]


def save_turn(hub, root, client, agent, session, args, tries=0):
    """The hook's own save (push_merging), with what comes of it written down. args: push's summary, prompt, next steps, model and event id."""
    old = read(hub, root)
    session = session if re.fullmatch(r'[\w.:-]{1,128}', session or '') else ''
    before = old if old and old.get('state') != 'saving' else (old or {}).get('before')
    before = {k: v for k, v in before.items() if k not in ('args', 'before')} if before else None
    rec = dict(state='saving', at=time.time(), since=(before or old or {}).get('since') or time.time(), client=client, agent=agent, args=list(args),
               sessions=_sessions(old, (agent, session)), tries=tries, before=before)
    _write(hub, root, rec)
    hub.SAVE_LEFT_OUT, hub.SAVED = {}, None
    try:
        hub.push_merging(root, *args)
        if session:
            hub.client_part('talk_here').saved(hub, agent, session)   # aihub-1.107.0: Talk shows its files with the conversation
    except Exception as e:
        waiting = list(getattr(e, 'files', None) or [])
        if waiting:   # everything else was saved: these wait for a person's or the agent's choice, which trying again cannot make
            now, more = time.time(), f' and {len(waiting) - 5} more' if len(waiting) > 5 else ''
            text = ('Changed here and on the hub, waiting for a choice (the rest is saved): ' + ', '.join(waiting[:5]) + more)[:TEXT]
            new = dict(state='left_out', why=text, at=now, sessions=rec['sessions'])
            same = bool(before and before.get('told') and before.get('why') == text and before.get('sessions') == rec['sessions'])
            _write(hub, root, dict(new, told=same or _tell(hub, root, new, text)))
        else:
            failed(hub, root, rec, why(root, e))
        raise
    worked(hub, root, (agent, session))


def failed(hub, root, rec, reason):
    tries, now = int(rec.get('tries') or 0) + 1, time.time()
    wait = WAITS[min(tries, len(WAITS)) - 1] if now - (rec.get('since') or now) < GIVE_WAY * 86400 else 86400
    text = 'Save failed: ' + reason
    before = rec.pop('before', None) or {}
    rec.update(state='failed', why=text, at=now, tries=tries, next=now + wait)
    rec['told'] = bool(before.get('told') and before.get('why') == text and before.get('sessions') == rec['sessions']) or _tell(hub, root, rec, text)
    _write(hub, root, rec)


def folders(hub):
    """The project folders this computer knows: where a hook last ran (projects.json) and the ones agent.json names."""
    found = []
    with contextlib.suppress(OSError, ValueError, AttributeError):
        found += list(hub.load(hub.CONFIG.with_name('projects.json')).values())
    with contextlib.suppress(Exception):
        found += [e.get('dir') for e in hub.agent_settings()['projects'].values() if isinstance(e, dict)]
    out = []
    for f in found:
        if isinstance(f, str) and f:
            p = Path(f).expanduser()
            if p not in out:
                out.append(p)
    return out


def _at_work(hub, root):
    """Whether an agent is at work in the folder: its own turn's end saves then, and what it is in the middle of is not saved half done. Only the
    newest entry counts: one from a session that was closed without a word would hold every later try back."""
    path = Path(root) / '.aihub' / 'agent-status.json'
    try:
        seen = hub.load(path)
        return bool(isinstance(seen, dict) and seen and list(seen.values())[-1] in ('working', 'asking') and time.time() - path.stat().st_mtime < WORKING)
    except (OSError, ValueError):
        return False


def due(hub):
    """The receiver, once the hub answered: tell it what it has not heard, and return the folders whose save is to be tried again now."""
    out, now = [], time.time()
    for root in folders(hub):
        if not _path(root).is_file():
            continue
        rec = read(hub, root)
        if not rec:
            continue
        if rec['state'] == 'saving':
            if now - (rec.get('at') or 0) < hub.HOOK_TIMEOUT + 60:
                continue   # a save going on now
            failed(hub, root, rec, 'it was cut off before it was done')
            rec = read(hub, root) or rec
        if not rec.get('told'):
            if _tell(hub, root, rec, rec.get('why') or ''):
                rec['told'] = True
                if rec['state'] == 'left_out' and not rec.get('why'):
                    with contextlib.suppress(OSError):
                        _path(root).unlink()
                    continue
                _write(hub, root, rec)
        if rec['state'] == 'failed' and rec.get('args') and now >= (rec.get('next') or 0) and not _at_work(hub, root):
            out.append(root)
    return out


def again(hub, root):
    """Try a folder's failed save again, as the hook would (in a job of its own, or in `agent --once`)."""
    rec = read(hub, root)
    if not rec or rec['state'] != 'failed' or not rec.get('args') or _at_work(hub, root):
        return
    was = hub.AGENT_KEY_FOR
    hub.AGENT_KEY_FOR = hub.hook_agent(rec.get('client') or '')   # the agent's own key, as in its hook
    try:
        last = (rec.get('sessions') or [['', '']])[-1]
        save_turn(hub, root, rec.get('client') or '', rec.get('agent') or last[0], last[1], rec['args'], rec.get('tries') or 0)
        hub.log(f'Saved {Path(root).name}: the save that failed at the end of a turn went through')
    except Exception as e:
        hub.log(f'{Path(root).name}: the save still fails: {why(root, e)}')
    finally:
        hub.AGENT_KEY_FOR = was
