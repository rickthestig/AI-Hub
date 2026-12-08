"""Which conversation each agent carries on next on this computer (client aihub-1.31.0, hub 1.70.0).

A handoff picked up here carries on this computer's own latest conversation with the agent on the project (switch_handoffs.handoff_conversation
reads .aihub/conversations.json, which the agents' hooks write). `report_conversations` tells the hub which conversation that is, for the portal's Computers
page and each person's own page: per project folder and agent, a short fingerprint of the conversation (never its id), the folder inside the
project it ran in, when it was last active, until when a pickup would still carry it on (handoff_resume_days in switch.json) and a short title.
The title is the agent's own name for the conversation where its transcript keeps one (Claude Code's custom title or summary), else the first
line of its first prompt; the hub strips secrets from it too. The transcript, its path and absolute folders never leave this computer.

`conversation_fresh_task` carries out the portal's Start fresh (a 'fresh' task): the record goes, so the next pickup starts a new conversation, and the
conversation's id is kept in .aihub/conversations-dropped.json (local, never uploaded) so a late hook of that same conversation does not bring
it back. agent.json settings: "report_conversations": false reports nothing (the hub forgets what it had), "conversation_titles": false
leaves the titles out, "remote_fresh": false refuses Start fresh on this computer.

Every function takes `hub`, the running aihub program (see agents.py).
"""
import contextlib
import hashlib
import json
import re
import time
from pathlib import Path


def conversation_resume_days(hub):
    """How old a conversation a pickup still carries on, in days (switch.json "handoff_resume_days", default 14; 0 or less: never)."""
    try:
        conf = hub.load(hub.CONFIG.with_name('switch.json'))
    except (OSError, ValueError):
        conf = {}
    try:
        return float((conf if isinstance(conf, dict) else {}).get('handoff_resume_days', 14))
    except (TypeError, ValueError):
        return 14.0


def conversation_folders(hub):
    """{project id: folder} for the enrolled project folders this computer knows: agent.json first, then projects.json (as a pickup finds
    them). A folder whose .aihub/state.json names another project is left out."""
    named = {}
    with contextlib.suppress(Exception):
        known = hub.load(hub.CONFIG.with_name('projects.json'))
        named.update({k: v for k, v in known.items() if isinstance(k, str) and isinstance(v, str)})
    with contextlib.suppress(Exception):
        for pid, entry in hub.agent_config()['projects'].items():
            if isinstance(pid, str) and isinstance(entry, dict) and isinstance(entry.get('dir'), str):
                named[pid] = entry['dir']
    out = {}
    for pid, folder in named.items():
        with contextlib.suppress(Exception):
            root = Path(folder).expanduser().resolve()
            if hub.load(root / '.aihub' / 'state.json').get('project') == pid:
                out[pid] = root
    return out


def conversation_title(hub, text):
    """The first line of `text`, at most 80 printable characters; '' for an agent's own notices (<task-notification>, <system-reminder>, ...)."""
    text = str(text or '').strip()
    if re.match(r'<[a-z][\w-]*>', text):
        return ''
    line = next((part for part in text.splitlines() if part.strip()), '')
    line = ' '.join(''.join(ch for ch in line if ch.isprintable()).split())
    return line if len(line) <= 80 else line[:77].rstrip() + '...'


def conversation_agent_title(hub, transcript):
    """The agent's own name for a conversation, where its transcript keeps one. Claude Code's transcript (a JSON line per event) holds
    {"type": "custom-title", "customTitle": ...} once the conversation is renamed, and {"type": "summary", "summary": ...} lines; the last
    of each in the first 64 KB and the last 256 KB counts, a custom title over a summary. Only read here: nothing of the transcript is sent."""
    if not transcript:
        return ''
    try:
        path = Path(str(transcript))
        if not path.is_file():
            return ''
        with open(path, 'rb') as f:
            head = f.read(65536)
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(65536, size - 262144))
            tail = f.read(262144) if size > 65536 else b''
    except (OSError, ValueError):
        return ''
    custom = summary = ''
    for line in head.splitlines() + tail.splitlines():
        if b'"custom-title"' not in line and b'"summary"' not in line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        if row.get('type') == 'custom-title' and isinstance(row.get('customTitle'), str) and row['customTitle'].strip():
            custom = row['customTitle']
        elif row.get('type') == 'summary' and isinstance(row.get('summary'), str) and row['summary'].strip():
            summary = row['summary']
    return hub.conversation_title(custom or summary)


def conversation_entries(hub, titles=True):
    """What each agent would carry on next here, one entry per project folder and agent (at most 200): project, agent, ref (the first 12
    hex digits of the conversation id's SHA-256, '' when only "the latest one in the folder" is known), folder (inside the project, '' for
    its top), at (last active), until (a pickup carries it on until then; 0 when this computer always starts a new one) and title."""
    days = hub.conversation_resume_days()
    out = []
    for pid, root in sorted(hub.conversation_folders().items()):
        try:
            known = hub.load(root / '.aihub' / 'conversations.json')
        except (OSError, ValueError):
            continue
        if not isinstance(known, dict):
            continue
        for agent, rec in sorted(known.items()):
            if not isinstance(rec, dict) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}', str(agent)):
                continue
            try:
                at = float(rec.get('at') or 0)
            except (TypeError, ValueError):
                continue
            if at <= 0:
                continue
            session = str(rec.get('session') or '')
            folder = ''
            with contextlib.suppress(Exception):
                where = Path(str(rec.get('cwd') or root)).resolve()
                if root in where.parents and where.is_dir():
                    folder = where.relative_to(root).as_posix()[:200]
            title = ''
            if titles:
                title = hub.conversation_agent_title(rec.get('transcript')) or hub.conversation_title(rec.get('title'))
            out.append(dict(project=pid, agent=str(agent), ref=hashlib.sha256(session.encode()).hexdigest()[:12] if re.fullmatch(r'[\w.:-]{1,128}', session) else '',
                            folder=folder, at=round(at, 1), until=round(at + days * 86400, 1) if days > 0 else 0, title=title))
            if len(out) >= 200:
                return out
    return out


def report_conversations(hub, force=False, quick=False):
    """Tell the hub what each agent here would carry on next (conversations_report, hub 1.70.0). The receiver calls it at each check-in and
    it sends when anything changed or six hours have passed; force sends now. quick (an agent's hook, when a new conversation starts): one
    try of at most 3 seconds, not more than every 30 seconds, and never a log line. agent.json "report_conversations": false sends an
    empty list (the hub forgets this computer's) and then nothing more. Quiet for a day on a hub before 1.70.0. Never raises. Returns what
    was sent, or None."""
    try:
        if not hub.CONFIG.exists():
            return None
        try:
            conf = hub.agent_config()
        except Exception:
            conf = {}
        path = hub.CONFIG.with_name('conversations-report.json')
        now = time.time()
        try:
            st = hub.load(path) if path.exists() else {}
        except (OSError, ValueError):
            st = {}
        st = st if isinstance(st, dict) else {}
        if not force and now < float(st.get('quiet_until') or 0):
            return None
        if quick and now - float(st.get('tried') or 0) < 30:
            return None
        rows = [] if conf.get('report_conversations') is False else hub.conversation_entries(titles=conf.get('conversation_titles') is not False)
        digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
        if not force and digest == st.get('digest') and now - float(st.get('sent') or 0) < 21600:
            return None
        st['tried'] = now
        sent = None
        try:
            hub.api('conversations_report', _retries=False, _timeout=3 if quick else 30, conversations=rows)
            st.update(digest=digest, sent=now)
            st.pop('quiet_until', None)
            sent = rows
        except RuntimeError as e:
            if 'Unknown operation' in str(e):
                st['quiet_until'] = now + 86400
            elif not quick:
                hub.log('Could not report the conversations on this computer: ' + str(e)[:200])
        hub.save(path, st)
        return sent
    except Exception as e:
        if not quick:
            with contextlib.suppress(Exception):
                hub.log('Could not report the conversations on this computer: ' + str(e)[:200])
        return None


def conversation_dropped(hub, root, session):
    """Whether Start fresh forgot this conversation in this project folder (.aihub/conversations-dropped.json), so it is not recorded again."""
    with contextlib.suppress(Exception):
        known = hub.load(Path(root) / '.aihub' / 'conversations-dropped.json')
        return bool(session) and session in (known.get('sessions') or [])
    return False


def conversation_fresh_task(hub, task, conf):
    """The portal's Start fresh: a 'fresh' task for a project (name: the agent, or '' for every agent). Forgets the conversation the next
    pickup here would carry on, so it starts a new one, and reports at once. agent.json "remote_fresh": false refuses. Returns (status, output)."""
    if conf.get('remote_fresh') is False:
        return 'skipped', 'Start fresh is turned off on this computer (agent.json "remote_fresh": false)'
    agent = str(task.get('name') or '')
    if agent and not re.fullmatch(r'[A-Za-z0-9._-]{1,64}', agent):
        return 'skipped', 'That is not an agent name'
    root = hub.conversation_folders().get(task.get('project'))
    if not root:
        return 'skipped', 'This computer has no folder for the project'
    path = root / '.aihub' / 'conversations.json'
    try:
        known = hub.load(path)
    except FileNotFoundError:
        known = {}
    except (OSError, ValueError):
        known = {}   # unreadable: starting fresh is what was asked, so it is replaced
    known = known if isinstance(known, dict) else {}
    gone = [a for a in list(known) if not agent or a == agent]
    sessions = [str(known[a].get('session') or '') for a in gone if isinstance(known[a], dict)]
    for a in gone:
        known.pop(a, None)
    hub.save(path, known)
    sessions = [s for s in sessions if re.fullmatch(r'[\w.:-]{1,128}', s)]
    if sessions:
        drop_path = root / '.aihub' / 'conversations-dropped.json'
        try:
            old = hub.load(drop_path).get('sessions') or []
        except (OSError, ValueError, AttributeError):
            old = []
        keep = [s for s in old if isinstance(s, str) and s not in sessions] + sessions
        hub.save(drop_path, {'sessions': keep[-50:]})
    hub.report_conversations(force=True)
    who = agent or 'agent'
    if not gone:
        return 'done', f'No {who} conversation was waiting here: the next handoff on this project starts a new one'
    return 'done', f"The next handoff here starts a new {who} conversation on this project (forgot {', '.join(sorted(gone))})"
