"""Backfilling past token usage (`aihub.py usage backfill`, the portal's Backfill button): read this computer's Claude Code and Codex
transcripts up to N days back, find the hub project each one belongs to, and report their usage with the same event ids the live hooks use,
so a second backfill or a live report never counts anything twice.

Part of token_usage.py until client aihub-1.57.0, where backfill_tokens was one function 230 lines long; it is now the steps below, with
the same behaviour. token_usage.backfill_tokens (and aihub.backfill_tokens) still run it. Every function takes `hub`, the running aihub
program, for its settings and helpers.
"""
import contextlib
import json
import os
import re
import time
from pathlib import Path

SAFE_SESSION = re.compile(r'[\w.:-]{1,128}')


def backfill_tokens(hub, days=400, dry_run=False, enrolled_only=False):
    """Scan local Claude Code and Codex transcripts up to `days` back and report past token usage to the hub using the exact same deterministic
    event IDs as live hooks (100% idempotent). Returns {files_scanned, entries_found, entries_sent, projects_matched, skipped_old, errors}."""
    days = max(1, min(3650, int(days)))
    errors = []
    stats = {'skipped_old': 0, 'entries_sent': 0}
    allowed = _allowed_projects(hub, dry_run, errors)
    projects = ProjectMap(hub, allowed)
    projects.add_known_folders()
    claude = _claude_with_projects(hub, projects, _claude_transcripts())
    entries, scanned = _scan_claude(hub, claude, projects.owners, days, enrolled_only, stats)
    more, scanned_codex = _scan_codex(hub, projects, _codex_rollouts(days), days, enrolled_only, stats)
    entries += more
    if entries and not dry_run:
        problem = hub.send_tokens(entries, backfill=True, stats=stats)
        if problem: errors.append(problem)
    return {
        'files_scanned': scanned + scanned_codex,
        'entries_found': len(entries),
        'entries_sent': 0 if dry_run else stats['entries_sent'],
        'projects_matched': len({e['project_id'] for e in entries if e.get('project_id')}),
        'skipped_old': stats['skipped_old'],
        'errors': errors,
    }


def _allowed_projects(hub, dry_run, errors):
    """The ids of the projects this key may report on, fetched once, so a transcript is never reported against another project; None when
    the hub could not say (then every project found counts)."""
    try:
        listed = hub.api('list_projects', _retries=True, _timeout=30)
    except (RuntimeError, OSError) as e:
        if not dry_run: errors.append('list_projects: ' + str(e))
        return None
    if not isinstance(listed, list): return None
    return {p['id'] for p in listed if isinstance(p, dict) and isinstance(p.get('id'), str) and p['id']}


class ProjectMap:
    """Which hub project a transcript's folder belongs to: the enrolled folder it is in (its .aihub/state.json), else the longest known folder
    (projects.json and agent.json) that contains it. Also gathers which message ids the live hooks already reported (usage-offsets.json in
    each enrolled folder), so a backfill never reports one again."""

    def __init__(self, hub, allowed):
        self.hub = hub; self.allowed = allowed
        self.prefixes = []     # (Path.parts, project id), longest first
        self.seen_prefixes = {}
        self.owners = {}       # message id -> event id, from every usage-offsets.json found
        self.seeded = set()
        self.cache = {}

    def add_known_folders(self):
        roots = set()
        with contextlib.suppress(Exception):
            known_file = self.hub.CONFIG.with_name('projects.json')
            if known_file.exists():
                known = self.hub.load(known_file)
                if isinstance(known, dict):
                    for pid, folder in known.items(): self._add(folder, pid, roots)
        with contextlib.suppress(Exception):
            conf = self.hub.agent_config()
            for pid, entry in (conf.get('projects') or {}).items():
                if isinstance(entry, dict): self._add(entry.get('dir', ''), pid, roots)
        self.prefixes.sort(key=lambda item: len(item[0]), reverse=True)
        for root in list(roots): self.seed_owners_from(root)

    def _add(self, folder, pid, roots):
        if not isinstance(folder, str) or not folder.strip() or not isinstance(pid, str) or not pid.strip(): return
        p = Path(folder).expanduser()
        roots.add(p)
        for parts in _path_forms(p):
            if parts and parts not in self.seen_prefixes:
                self.seen_prefixes[parts] = pid
                self.prefixes.append((parts, pid))

    def seed_owners_from(self, folder):
        """Read (never change) an enrolled folder's usage-offsets.json message owners."""
        try: key = str(Path(folder).expanduser().resolve())
        except OSError: key = str(folder)
        if key in self.seeded: return
        self.seeded.add(key)
        path = Path(folder).expanduser() / '.aihub' / 'usage-offsets.json'
        with contextlib.suppress(OSError, ValueError):
            if path.is_symlink() or not path.is_file(): return
            data = self.hub.load(path)
            msgs = data.get('messages') if isinstance(data, dict) else None
            if isinstance(msgs, dict):
                for mid, fid in msgs.items():
                    if isinstance(mid, str) and isinstance(fid, str) and mid not in self.owners: self.owners[mid] = fid

    def resolve(self, cwd):
        """(project id this key may report on or '', the enrolled folder found or None) for a transcript's working folder."""
        if not cwd: return '', None
        if cwd in self.cache: return self.cache[cwd]
        p = Path(cwd).expanduser()
        pid, found_root = self._enrolled(p)
        if not pid and self.prefixes: pid = self._longest_known(p)
        if pid and self.allowed is not None and pid not in self.allowed: pid = ''
        self.cache[cwd] = (pid, found_root)
        return pid, found_root

    def _enrolled(self, p):
        is_dir = False
        with contextlib.suppress(OSError): is_dir = p.is_dir()
        if not is_dir: return '', None
        with contextlib.suppress(OSError):
            rp = p.resolve()
            for d in (rp, *rp.parents):
                state = d / '.aihub' / 'state.json'
                try:
                    if state.is_symlink() or not state.is_file(): continue
                    got = self.hub.load(state)
                    if isinstance(got, dict) and isinstance(got.get('project'), str) and got['project']: return got['project'], d
                except (OSError, ValueError): continue
        return '', None

    def _longest_known(self, p):
        pid = ''; best = 0
        for parts in _path_forms(p):
            for pref, mapped in self.prefixes:
                n = len(pref)
                if n > best and len(parts) >= n and parts[:n] == pref:
                    pid = mapped; best = n
                    break
        return pid


def _path_forms(p):
    """A folder's path parts as written (normalised) and, when different, resolved."""
    forms = [Path(os.path.normpath(str(p))).parts]
    with contextlib.suppress(OSError):
        r = p.resolve().parts
        if r != forms[0]: forms.append(r)
    return forms


def extract_cwd(file, kind):
    """The first working folder a Claude Code ('claude') or Codex transcript records, or ''."""
    with contextlib.suppress(OSError):
        with open(file, 'rb') as f:
            for raw in f:
                if b'"cwd"' not in raw: continue
                try: line = json.loads(raw)
                except ValueError: continue
                cwd = _cwd_of(line, kind) if isinstance(line, dict) else ''
                if cwd: return cwd
    return ''


def _cwd_of(line, kind):
    if kind != 'claude':
        payload = line.get('payload')
        if line.get('type') in ('session_meta', 'turn_context') and isinstance(payload, dict):
            cwd = payload.get('cwd')
            if isinstance(cwd, str) and cwd.strip(): return cwd.strip()
    cwd = line.get('cwd')
    return cwd.strip() if isinstance(cwd, str) and cwd.strip() else ''


def _real_dir(path):
    try: return not path.is_symlink() and path.is_dir()
    except OSError: return False


def _real_file(path):
    try: return not path.is_symlink() and path.is_file()
    except OSError: return False


def _claude_transcripts():
    """Every Claude Code transcript and subagent transcript here, oldest first, skipping links: (mtime, path text, path, session id,
    parent transcript or None)."""
    found = []
    base = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects'
    if not _real_dir(base): return found
    with contextlib.suppress(OSError):
        for proj_dir in base.iterdir():
            if _real_dir(proj_dir): found += _claude_in(proj_dir)
    found.sort(key=lambda t: (t[0], t[1]))
    return found


def _claude_in(proj_dir):
    found = []
    with contextlib.suppress(OSError):
        for item in proj_dir.iterdir():
            try:
                if item.is_symlink(): continue
                if item.is_file() and item.suffix == '.jsonl': found.append((item.stat().st_mtime, str(item), item, item.stem, None))
                elif item.is_dir() and _real_dir(item / 'subagents'): found += _subagents(item, proj_dir / (item.name + '.jsonl'))
            except OSError: continue
    return found


def _subagents(item, parent_file):
    found = []
    for sf in (item / 'subagents').glob('*.jsonl'):
        try:
            if _real_file(sf): found.append((sf.stat().st_mtime, str(sf), sf, item.name, parent_file))
        except OSError: continue
    return found


def _claude_with_projects(hub, projects, files):
    """[(transcript, session id, project id)], each subagent transcript taking its parent's folder when it has none of its own. Seeds the
    message owners from each enrolled folder found, before any transcript is read."""
    out = []; parent_cwd = {}
    for _mtime, _s, file, sess, parent_file in files:
        cwd = extract_cwd(file, 'claude')
        if not cwd and parent_file is not None:
            key = str(parent_file)
            if key not in parent_cwd:
                with contextlib.suppress(OSError):
                    parent_cwd[key] = extract_cwd(parent_file, 'claude') if _real_file(parent_file) else ''
            cwd = parent_cwd.get(key, '')
        pid, found_root = projects.resolve(cwd)
        if found_root is not None: projects.seed_owners_from(found_root)
        out.append((file, sess, pid))
    return out


def _scan_claude(hub, resolved, owners, days, enrolled_only, stats):
    entries = []; scanned = 0
    seen = {'messages': owners}
    for file, sess, pid in resolved:
        scanned += 1
        if enrolled_only and not pid: continue
        got, marks = hub.claude_tokens(str(file), sess, seen, max_age_days=days, keep_days=None, full_read=True, include_subagents=False, stats=stats)
        if isinstance(marks, dict) and isinstance(marks.get('messages'), dict): owners.update(marks['messages'])
        safe = sess if SAFE_SESSION.fullmatch(sess or '') else ''
        for e in got:
            e.update(project_id=pid, agent='claude', session=safe)
            entries.append(e)
    return entries, scanned


def _codex_rollouts(days):
    """Every Codex rollout in the day folders from tomorrow back `days` days, oldest first, skipping links: (mtime, path text, path)."""
    found = []; seen = set()
    base = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex') / 'sessions'
    if not _real_dir(base): return found
    now = time.time()
    for back in range(-1, days + 1):
        day = time.localtime(now - back * 86400)
        y_dir = base / time.strftime('%Y', day); m_dir = y_dir / time.strftime('%m', day); d_dir = m_dir / time.strftime('%d', day)
        try:
            if y_dir.is_symlink() or m_dir.is_symlink() or not _real_dir(d_dir): continue
        except OSError: continue
        with contextlib.suppress(OSError):
            for cand in d_dir.glob('rollout-*.jsonl'):
                key = str(cand)
                if key in seen or not _real_file(cand): continue
                seen.add(key)
                with contextlib.suppress(OSError): found.append((cand.stat().st_mtime, key, cand))
    found.sort(key=lambda t: (t[0], t[1]))
    return found


def _scan_codex(hub, projects, files, days, enrolled_only, stats):
    entries = []; scanned = 0
    for _mtime, _s, file in files:
        scanned += 1
        pid, _root = projects.resolve(extract_cwd(file, 'codex'))
        if enrolled_only and not pid: continue
        got, marks = hub.codex_tokens('', {}, transcript=str(file), max_age_days=days, keep_days=None, full_read=True, stats=stats)
        tid = next(iter(marks.get('codex') or {}), '') if isinstance(marks, dict) else ''
        safe = tid if SAFE_SESSION.fullmatch(tid or '') else ''
        for e in got:
            e.update(project_id=pid, agent='codex', session=safe)
            entries.append(e)
    return entries, scanned
