#!/usr/bin/env python3
"""Portal layout check: start a disposable hub with sample data, open every view in headless Chromium and fail on what tests cannot see.

Checked at 2560 px (wide), 1400 px and 390 px, in dark and light: page and console errors, failed requests, sideways scrolling, form controls squeezed below a
usable width or pushed off screen, and overlapping controls in a row. Every tab is opened: a view's own tabs (Connect devices, Skills), the Settings page's
tabs and a project's tabs. Screenshots of every view go to --out (default: a temporary folder).

One tablet width (900 px, hub 1.213.0) is looked at as well, the main views only, and that pass is ADVISORY: what it finds is printed with
the prefix "advisory (tablet): " and kept in tablet-advisory.txt beside the screenshots, and it never changes the exit status.

Needs the hub's requirements plus Playwright (`pip install playwright`) and a Chromium: either Playwright's own (`playwright install chromium`)
or a system one (found on PATH, or given with --chromium / AIHUB_CHROMIUM). Exit status 0 = passed, 1 = layout problems, 2 = cannot run here.
Run from anywhere: it changes to the repository root. Nothing outside its temporary folders is touched.
"""
import argparse, hashlib, json, os, shutil, socket, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIDTHS = (2560, 1400, 390)
SCHEMES = ('dark', 'light')
VIEWS = ('projects', 'connections', 'board', 'skills', 'memories', 'status')
DETAIL_TABS = ('overview', 'files', 'history', 'storage', 'handoff', 'settings')
ROWS = '.search-row, .update-row, .actions, .row-actions, .panel-heading, .field-pair, .project-actions, .diff-row'
MIN_CONTROL = 40  # px: narrower than this an input or select cannot show its text
TABLET_WIDTH = 900  # 1.213.0: one width between the phone and the desktop layouts (the sidebar is a rail of icons there); see tablet_pass
ADVISORY = 'advisory (tablet): '
tablet = {'notes': [], 'views': 0}  # what tablet_pass found, for main() to print; never part of the problems that fail the check

PROBE = r'''([minControl, rows]) => {
  const problems = [], vw = innerWidth, seen = new Set();
  const controls = 'input:not([type=checkbox]):not([type=radio]):not([type=file]), select, textarea, button, a.button, label.button';
  const visible = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && !e.closest('[hidden],dialog:not([open]),details:not([open]) > :not(summary)'); };
  const name = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).join('.') : ''))
    + (e.textContent && e.textContent.trim() ? ' "' + e.textContent.trim().slice(0, 30) + '"' : '');
  const add = m => { if (!seen.has(m)) { seen.add(m); problems.push(m); } };
  if (document.documentElement.scrollWidth > vw + 1) add(`page scrolls sideways (${document.documentElement.scrollWidth}px wide in a ${vw}px window)`);
  for (const e of document.querySelectorAll('main input:not([type=checkbox]):not([type=radio]):not([type=file]), main select, main textarea, main button, main .button')) {
    if (!visible(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.left < -1 || r.right > vw + 1) add(`${name(e)} sticks out of the window (${Math.round(r.left)}..${Math.round(r.right)} of ${vw})`);
    if (!/button/i.test(e.tagName) && !e.classList.contains('button') && r.width < minControl) add(`${name(e)} squeezed to ${Math.round(r.width)}px`);
  }
  for (const row of document.querySelectorAll(rows)) {
    if (!visible(row)) continue;
    // A wrapper squeezed narrower than the control it holds (the control then spills over its neighbours).
    for (const kid of row.children) {
      const c = kid.matches(controls) ? null : kid.querySelector(controls);
      if (!c || !visible(c)) continue;
      const k = kid.getBoundingClientRect(), r = c.getBoundingClientRect();
      if (r.width - k.width > 4) add(`${name(c)} (${Math.round(r.width)}px) spills out of its ${Math.round(k.width)}px wrapper in ${name(row)}`);
    }
    // The controls themselves, at any depth, must not cover each other.
    const items = [...row.querySelectorAll(controls)].filter(visible).filter(e => getComputedStyle(e).position !== 'absolute');
    for (let i = 0; i < items.length; i++) for (let j = i + 1; j < items.length; j++) {
      if (items[i].contains(items[j]) || items[j].contains(items[i])) continue;
      const a = items[i].getBoundingClientRect(), b = items[j].getBoundingClientRect();
      const x = Math.min(a.right, b.right) - Math.max(a.left, b.left), y = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (x > 2 && y > 2) add(`${name(items[i])} overlaps ${name(items[j])} in ${name(row)}`);
    }
  }
  return problems;
}'''


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def find_chromium(given):
    for c in (given, os.environ.get('AIHUB_CHROMIUM'), *(shutil.which(n) for n in ('chromium', 'chromium-browser', 'google-chrome', 'google-chrome-stable'))):
        if c and Path(c).exists(): return c
    return None  # Playwright's own browser, if installed


def start_hub(tmp, port):
    """The real server, in this process, on 127.0.0.1. Requests without credentials are the portal (as behind the proxy); /remote/ is /api/."""
    token = 'layout-check-' + os.urandom(8).hex()
    (tmp / 'web-token').write_text(token)
    os.environ.update(AI_DATA=str(tmp / 'data'), WEB_TOKEN_FILE=str(tmp / 'web-token'), PUBLIC_ORIGIN=f'http://127.0.0.1:{port}', AI_BACKGROUND='0',
                      AI_BACKUP_DIR=str(tmp / 'data' / 'backups'))   # a backup the check makes stays in its own folder
    (tmp / 'data').mkdir()
    os.chdir(ROOT); sys.path.insert(0, str(ROOT))
    import server, store, uvicorn
    inner = server.app

    async def app(scope, receive, send):
        if scope['type'] == 'http':
            headers = list(scope['headers'])
            if not any(k == b'authorization' for k, _ in headers): headers.append((b'authorization', b'Bearer ' + token.encode()))
            scope = dict(scope, headers=headers)
        await inner(scope, receive, send)

    srv = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
    threading.Thread(target=srv.run, daemon=True).start()
    deadline = time.monotonic() + 30
    while not srv.started:
        if time.monotonic() > deadline: raise RuntimeError('the disposable hub did not start')
        time.sleep(0.05)
    return srv, store, server


def seed(store, server):
    """Enough data that every view has rows, lists and long text to lay out."""
    import base64
    enc = lambda s: base64.b64encode(s.encode()).decode()
    p = store.create_project('Layout check project with a fairly long name', 'Sample project for the portal layout check.')['id']
    store.checkpoint(p, 0, 'First import', files={'README.md': enc('# Sample\n'), 'src/app.py': enc('def main():\n    return "hello"\n'),
                     'scripts/run.sh': enc('#!/bin/sh\necho hi\n')}, prompt='Set up the sample', next_steps='Check the layout')
    store.checkpoint(p, 1, 'Second change', files={'src/app.py': enc('def main():\n    return "hello, world"\n')})
    store.create_project('Second project', 'Another')
    store.skill_publish('layout-sample', {'SKILL.md': '---\nname: layout-sample\ndescription: A sample skill for the layout check.\n---\nDo the thing.\n'}, 'first', 'web')
    store.memory_save('', 'preferred-language', 'Answers in English.', hub_wide=True)
    # Memory tidy-up (hub 1.37.0): the same name with other text in a project, so the Memories view's tidy-up panel has a row with long text.
    if getattr(store, 'memory_tidy', None):
        store.memory_save(p, 'preferred-language', 'Answers in German for this project ' + 'averyveryverylongunbrokenword' * 3)
    for label, host, version in (('Laptop client', 'laptop', 'aihub-1.0'), ('Server client', 'server', server.client_version() or 'aihub-1.0')):
        t = store.tokens_create(label); fp = hashlib.sha256(host.encode()).hexdigest()
        store.token_auth(t['token'], fp)
        store.device_enroll(t['id'], {'hostname': host, 'client': version, 'agents': 'claude:terminal,codex:desktop'})
        # Agents now: one row per state, with a long unbroken task, so both panels (Projects and Connect devices) are laid out.
        for agent, state, session in (('claude', 'working', 'a1'), ('codex', 'asking', 'a2'), ('opencode', 'stopped', 'a3')):
            if getattr(store, 'agent_status_report', None):
                store.agent_status_report(t['id'], agent, state, session + host, p, 'layout-check-folder-with-a-long-name',
                                          'Make the sample page look right at every width ' + 'averyveryverylongunbrokenword' * 4,
                                          **({'result': 'Changed src/app.py so the greeting fits ' + 'averyveryverylongunbrokenword' * 4}
                                             if state == 'stopped' and getattr(store, 'agent_results_list', None) else {}))
    # The agent board (hub 1.61.0; its own view since 1.62.0): a worker on the roster, tasks with long titles, a big one that waits for another
    # and a product, so the Board lays out its columns, cards and roster.
    if getattr(store, 'board_task_add', None):
        ranked = {'rank': 1} if 'rank' in store.board_agent_set.__code__.co_varnames else {}   # hub 1.62.0: a preference
        store.board_agent_set(t['id'], 'worker', agent='claude', model='sonnet', label='Server worker ' + 'averyveryverylongunbrokenword' * 2, **ranked)
        # Hub 1.64.0: the agents and models this computer reports, long names included, and a worker that any computer with the agent may take.
        if getattr(store, 'agent_models_report', None):
            store.agent_models_report(t['id'], {'claude': {'name': 'Claude Code', 'models': ['opus', 'sonnet', 'haiku', 'fable', 'mythos'], 'unattended': True},
                                                'opencode': {'name': 'OpenCode', 'unattended': True, 'models': ['opencode/deepseek-v4-flash-free',
                                                             'vibe/mistral-large-4', 'vibe/glm-5.3'] + ['vibe/' + 'averyveryverylongunbrokenword' * 3 + str(n) for n in range(8)]}})
            store.board_agent_set('', 'worker', agent='opencode', model='mistral large 4 ' + 'averyveryverylongunbrokenword' * 2, max_parallel=2)
        # Hub 1.73.0: every new item goes to the leader first (kind item, the default), so the two ready tasks say kind task, and the item
        # (its title long and unbroken) shows in the Items strip above the columns.
        first = store.board_task_add('Make the greeting fit every width ' + 'averyveryverylongunbrokenword' * 3, 'Check it on a phone too.', p, kind='task')
        store.board_task_add('Rework the layout of the sample page', '', p, size='big', priority=1, depends=[first['id']], kind='task')
        store.board_task_add('A small shop for the sample ' + 'averyveryverylongunbrokenword' * 3, 'A page that lists three things and a basket ' + 'averyveryverylongunbrokenword' * 2, p, kind='product')
    # Scratchpad (hub 1.31.0): an open intent on a line range and an open question, so the project's Scratchpad panel has rows.
    if getattr(store, 'scratchpad_post', None):
        store.scratchpad_post(p, 'intent', 'Reworking the greeting so every width shows ' + 'averyveryverylongunbrokenword' * 3,
                              paths=[{'path': 'src/app.py', 'start_line': 1, 'end_line': 2}, 'scripts/'], session='a1laptop', agent='claude')
        store.scratchpad_post(p, 'question', 'Is anyone else changing README.md this afternoon?', session='a2server', agent='codex')
    store.handoff_create('web', p, '', 'Continue the layout work', '')
    # The audit trail (hub 1.40.0): a save by a key with a long session, a refused call and a sign-in, so Settings, Security lays out its rows.
    if getattr(store, 'audit_trail_record', None):
        store.audit_trail_record('checkpoint', key=t['id'], target=p, project=p, session='session-' + 'averyveryverylongunbrokenword' * 3, agent='claude',
                                 address='2001:db8:85a3::8a2e:370:7334', via='mcp', detail={'files': {'count': 12, 'first': ['src/' + 'averyveryverylongunbrokenword' * 3 + '.py']}, 'revision': 3})
        store.audit_trail_record('key_check', outcome='refused', kind='sign-in', key_label='Unknown or expired key', target='/api/rpc', address='198.51.100.23',
                                 via='http', detail={'why': 'Invalid token', 'status': 401})
        store.audit_trail_record('sign_in', kind='sign-in', key='web', target='portal', address='192.0.2.10', via='http', detail={'method': 'passkey'})
    # Refusals and failures (hub 1.83.0): a long why, a reason pill and the seven-day summary line with its reason buttons.
    if getattr(store, 'audit_trail_problem', None):
        store.audit_trail_problem('checkpoint', 'refused', 'stale_base', 'Conflict: server revision is 41; ' + 'averyveryverylongunbrokenword' * 6, key=t['id'],
                                  target=p, project=p, session='session-layout', agent='claude')
        store.audit_trail_problem('task_failed', 'failed', 'deploy', 'Error: tests failed (2 of 40)', key=t['id'], target='sync revision 3', project=p, via='computer')
    # Secret checks (hub 1.41.0): a refused save with a found secret, so the trail lays out its row (where and how many, never the value).
    if getattr(store, 'secret_check_settings', None) and getattr(store, 'audit_trail_record', None):
        store.audit_trail_record('secret_found', outcome='refused', kind='change', key=t['id'], target=p, project=p, agent='claude', via='mcp',
                                 detail={'during': 'patch_files', 'area': 'saves', 'count': 2, 'kinds': ['GitHub token', 'Possible secret'],
                                         'places': ['src/' + 'averyveryverylongunbrokenword' * 3 + '.py:3', 'config/app.env:1']})
    # Removals need the owner's yes (hub 1.36.0): on, with an ask, so the project's Settings tab lays out the whole panel.
    if getattr(store, 'removal_guard_set', None):
        store.removal_guard_set(p, True)
        try: store.checkpoint(p, 2, 'Try a removal', deleted=['scripts/run.sh'], auth=t['id'])
        except store.Forbidden: pass
    # More than one person (hub 1.32.0): the People tab, a person's key and the project's Members panel show only on a multi-user hub.
    if getattr(store, 'hub_mode_set', None):
        store.hub_mode_set('multi')
        sam = store.person_add('Sam Rivera-Longname-for-the-layout-check', 'maintainer', 'Works on the sample project ' + 'averyveryverylongunbrokenword' * 2)
        store.person_add('Viewer Person', 'viewer')
        k = store.tokens_create('Sam laptop client', sam['id'])
        store.project_member_set(p, sam['id'], 'member')
        # Locks (hub 1.30.0) held by a person's agent: a section with a long note and a folder, so the project's Locks panel has rows.
        if getattr(store, 'lock_files', None):
            store.lock_files(p, [{'path': 'src/app.py', 'start_line': 1, 'end_line': 2, 'note': 'Renaming main ' + 'averyveryverylongunbrokenword' * 2},
                                 {'path': 'scripts/'}], session='s1sam', agent='claude', auth=k['id'])
        # Agent guardrails (hub 1.42.0): a person's rule and a paused key of theirs, so Settings, Security lays out the People rows and pills.
        if getattr(store, 'guardrail_person_set', None):
            store.guardrail_person_set(sam['id'], {'actions': ['save'], 'per_minute': 60})
            store.guardrail_key_set(k['id'], {'paused': True})
    # Agent guardrails (hub 1.42.0): a key with its own rule and a call it refused, so the keys list and the audit trail lay out their rows.
    if getattr(store, 'guardrail_key_set', None):
        store.guardrail_key_set(t['id'], {'actions': ['save', 'handoff'], 'per_minute': 120, 'per_hour': 2400})
        if getattr(store, 'audit_trail_record', None):
            store.audit_trail_record('task_create', outcome='refused', kind='change', key=t['id'], target=p, project=p, via='rpc',
                                     detail={'why': 'Guardrail: this key may not run deploys or other work on home computers; it may read, save, handoff.',
                                             'guardrail': 'action', 'status': 403})
    # Usage and cost (hub 1.54.0): token reports from a computer with a model the hub has no price for, a budget past its warning share, a
    # tokens budget and a quota for each project, so the Status page's Usage and cost panel lays out its rows, bars, budgets and quotas.
    if getattr(store, 'usage_tokens_report', None):
        store.usage_tokens_report(t['id'], [dict(input=120000, output=8000, cache_read=900000, model='claude-sonnet-4-6', project_id=p, agent='claude', session='a1laptop'),
                                            dict(input=40000, output=2000, model='claude-opus-4-8', project_id=p, agent='codex'),
                                            dict(input=5000, output=500, model='acme-' + 'averyveryverylongunbrokenword' * 2, agent='opencode')])
        store.usage_budget_set('project', p, amount=1, warn_at=50)
        store.usage_budget_set('hub', amount=50_000_000, metric='tokens')
        store.storage_quota_set('projects', bytes=2000, mode='warn')
    # One approvals inbox (hub 1.43.0): a deploy waiting for a yes, a declined removal and a person whose deploys always wait, so Settings,
    # Approvals lays out its waiting, rules and decided rows (the removal asked for above waits there too).
    if getattr(store, 'approval_rule_set', None):
        store.home_set(p, t['id'])
        store.approval_rule_set('deploys', 'approve', project_id=p)
        rev = store.get_project(p, history=False)['revision']
        store.checkpoint(p, rev, 'Add notes for the team', files={'docs/notes.md': enc('# Notes\n')}, auth=t['id'])
        try: store.checkpoint(p, rev + 1, 'Try another removal', deleted=['README.md'], auth=t['id'])
        except store.Forbidden: pass
        store.approval_decline([i for i in store.approvals_inbox()['waiting'] if i['kind'] == 'removal'][-1]['id'])
        if store.approvals_settings()['mode'] == 'multi':
            person = next(x for x in store.approvals_settings()['people'] if x['name'].startswith('Sam '))
            store.approval_rule_set('deploys', 'approve', person=person['id'])
    # Retention, legal holds and data export (hub 1.55.0): an open hold with a long reason and an ended one, so Settings, Data lays out its rows.
    if getattr(store, 'legal_hold_place', None):
        second = next(x['id'] for x in store.list_projects() if x['name'] == 'Second project')
        store.legal_hold_place('project', second, 'Matter 2026-114: keep everything about this project ' + 'averyveryverylongunbrokenword' * 3)
        ended = store.legal_hold_place('project', p, 'Request from the client to keep the sample project')
        store.legal_hold_end(ended['id'], 'The request was withdrawn ' + 'averyveryverylongunbrokenword' * 2)
    # Restore from a backup (hub 1.56.0): one backup, so Settings, Data lists a copy to open.
    if getattr(store, 'restore_sources', None): store.backup_now()
    return p


checked = [0]  # views laid out and checked, counted as run() opens them

# 1.77.0: see-through panels. One more round at each width and scheme with a colour theme, a Bold texture and See-through set to Strong (as
# static/app.js saves them in this browser): the projects list, the Settings page and the Colours dialog, laid out and checked like the rest,
# and a check that the sidebar really is see-through then, and solid again when the system asks for more contrast.
GLASS_LOOK = {'aihub-palette': 'violet', 'aihub-texture': 'halftone', 'aihub-texture-strength': 'bold', 'aihub-glass': 'strong'}
ALPHA = "s => { const m = getComputedStyle(document.querySelector(s)).backgroundColor.match(/[\\d.]+/g) || []; return m.length > 3 ? +m[3] : 1; }"


# 1.194.1: Home, also at the width a phone in desktop mode gives (980 px, the sidebar beside it): Needs your attention runs across Home, and
# no row's title is squeezed (a project name used to wrap one letter per line).
HOME_WIDTHS = (980,) + WIDTHS
HOME_PROBE = r'''() => {
  const out = [], box = document.querySelector('#home-overview');
  if (!box) return ['Home has no #home-overview'];
  const full = box.getBoundingClientRect().width, a = box.querySelector('.home-attention');
  if (a && a.getBoundingClientRect().width < full * 0.9) out.push(`Needs your attention is ${Math.round(a.getBoundingClientRect().width)}px of Home's ${Math.round(full)}px`);
  for (const s of box.querySelectorAll('.home-row > span:first-child')) {
    const r = s.getBoundingClientRect();
    if (r.width > 0 && r.width < 96) out.push(`a Home row's title "${s.textContent.trim().slice(0, 30)}" is squeezed to ${Math.round(r.width)}px`);
  }
  return out;
}'''


def home_pass(browser, url, out, problems):
    for width in HOME_WIDTHS:
        page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme='dark')
        errors = []
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('dialog', lambda d: d.dismiss())
        page.goto(url); page.wait_for_load_state('networkidle')
        tag = f'{width}px dark home'
        if not page.query_selector('#home-tab'):
            page.close(); continue   # a portal with no Home
        page.click('#home-tab', force=True); page.wait_for_load_state('networkidle')
        try: page.wait_for_selector('#home-overview .home-grid', timeout=15000)
        except Exception:
            problems.append(f'{tag}: Home did not draw'); page.close(); continue
        checked[0] += 1
        page.wait_for_timeout(250)
        page.screenshot(path=str(out / f'{width}-dark-home.png'), full_page=True)
        for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + page.evaluate(HOME_PROBE) + errors: problems.append(f'{tag}: {p}')
        page.close()


# 1.236.0: Arrange (static/js/widgets-arrange.js) with a real mouse, real keys and real touches: the widgets of Home are dragged and resized, never
# overlap, are where they were left after a reload, and one press puts the page back. Where things landed is printed as advisory lines.
ARRANGE_AT = r'''() => { const g = document.querySelector('#widgets-projects .widgets-grid'), o = g.getBoundingClientRect(), all = [], out = [];
  for (const s of g.querySelectorAll(':scope > .widget-slot:not([data-widget-off])')) { const r = s.getBoundingClientRect(), k = [...s.children].find(n => !n.classList.contains('widget-frame') && !n.hidden);
    if (r.height > 1) all.push({id: s.dataset.widgetId, x: Math.round(r.left - o.left), y: Math.round(r.top - o.top), w: Math.round(r.width), h: Math.round(r.height), in: k ? Math.round(k.getBoundingClientRect().height) : 0, wide: k ? k.scrollWidth - k.clientWidth : 0}); }
  for (const a of all) { if (a.x < -1 || a.x + a.w > o.width + 1) out.push(`${a.id} leaves the page (${a.x} to ${a.x + a.w} of ${Math.round(o.width)})`);
    if (a.wide > 1) out.push(`${a.id} scrolls sideways by ${a.wide}px in ${a.w}px`);
    if (a.in > a.h + 1) out.push(`${a.id} is ${a.in}px tall in a place of ${a.h}px`);
    for (const b of all) if (a !== b && a.x < b.x + b.w - 1 && b.x < a.x + a.w - 1 && a.y < b.y + b.h - 1 && b.y < a.y + a.h - 1) out.push(`${a.id} lies over ${b.id}`); }
  return {all, out, cols: g.classList.contains('is-one') ? 'one' : g.classList.contains('is-free') ? 'free' : 'flow', width: Math.round(o.width)}; }'''

# 1.240.0: a point in the middle of what shows of a widget, below its bar, that a finger there would really touch; null when something else is there.
FINGER_AT = '''s => { const r = s.querySelector('.widget-frame').getBoundingClientRect(), bar = s.querySelector('.widget-grip').getBoundingClientRect(),
  foot = document.querySelector('.widgets-arrange-bar').getBoundingClientRect().top, x = r.left + r.width / 2, y = (Math.max(bar.bottom, 0) + Math.min(r.bottom, foot, innerHeight)) / 2, n = document.elementFromPoint(x, y);
  return n && n.closest('.widget-slot') === s && !n.closest('.widget-grip, .widget-more, .widget-handle') ? {x, y, up: scrollY, down: document.documentElement.scrollHeight - innerHeight - scrollY} : null; }'''

arranged = []   # what arrange_pass saw, for main() to print


def arrange_pass(browser, url, out, problems):
    notes = []
    for width, touch in ((1400, False), (900, False), (390, True)):
        tag = f'{width}px arrange'
        ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme='light' if touch else 'dark', has_touch=touch, is_mobile=touch)
        page = ctx.new_page(); page.set_default_timeout(10000); errors = []
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)

        def look(where, wait=400):
            page.wait_for_timeout(wait); checked[0] += 1
            page.screenshot(path=str(out / f'{width}-arrange-{where}.png'), full_page=True)
            got = page.evaluate(ARRANGE_AT)
            for p in got['out'] + page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {p}')
            errors.clear()
            notes.append(f"{width}px {where} ({got['cols']}, {got['width']}): " + ' '.join(f"{a['id']}@{a['x']},{a['y']}+{a['w']}x{a['h']}" for a in got['all']))
            return {a['id']: a for a in got['all']}

        def expect(ok, what):
            if not ok: problems.append(f'{tag}: {what}')

        try:
            page.goto(url); page.wait_for_load_state('networkidle')
            page.click('#home-tab', force=True); page.wait_for_load_state('networkidle')
            page.wait_for_selector('#home-overview .home-grid'); area = '#widgets-projects '
            before = look('before')
            page.click(area + '.widgets-arrange'); page.wait_for_selector(area + '.widget-frame')
            first = look('open'); expect({'home-totals', 'home-queue', 'approvals', 'agents-now'} & set(first) >= {'home-totals', 'agents-now'}, f'not every widget has its bar ({sorted(first)})')
            slot = lambda i: page.locator(f'{area}[data-widget-id="{i}"]')
            grip = lambda i: slot(i).locator('.widget-grip')
            if not touch:
                grip('agents-now').scroll_into_view_if_needed(); b = grip('agents-now').bounding_box(); top = lambda: page.locator(area + '.widgets-grid').bounding_box()['y']
                page.mouse.move(b['x'] + 60, b['y'] + 12); page.mouse.down(); page.mouse.move(b['x'] + 60, b['y'] - 60, steps=6)
                for _ in range(250):   # near the top edge the page scrolls by itself until Home's top is in reach: a slow computer needs its time. The top of the page, not its first widget: that one makes room and moves away
                    if top() > 60: break
                    page.mouse.move(b['x'] + 60, 20); page.wait_for_timeout(60)
                for _ in range(2): page.mouse.move(b['x'] + 60, top() + 6, steps=8); page.wait_for_timeout(120)   # twice: it may have scrolled on
                expect(page.locator(area + '.widget-landing').count() == 1, 'no box shows where the widget lands')
                page.screenshot(path=str(out / f'{width}-arrange-held.png'))
                page.mouse.up()
                got = look('dropped'); expect(got['agents-now']['y'] < got['home-totals']['y'], 'a widget dropped at the top did not land there')
                h = slot('agents-now').locator('.widget-handle.at-se'); h.scroll_into_view_if_needed(); b = h.bounding_box(); x, y = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
                page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x - got['agents-now']['w'] / 2, y - 60, steps=10); page.mouse.up()
                small = look('resized'); expect(small['agents-now']['w'] < got['agents-now']['w'] * 0.7, f"dragging the corner left {small['agents-now']['w']}px of {got['agents-now']['w']}px")
                grip('approvals').focus() if grip('approvals').count() else grip('home-totals').focus()
                page.keyboard.press('ArrowDown'); page.keyboard.press('Shift+ArrowLeft'); page.keyboard.press('ArrowRight')
                look('keys')
                page.keyboard.press('Enter'); page.wait_for_selector('dialog.widgets-dialog[open]'); look('options'); page.keyboard.press('Escape')
                page.wait_for_selector('dialog.widgets-dialog:not([open])', state='attached')
            else:
                cdp = ctx.new_cdp_session(page); send = lambda kind, x=0, y=0: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [] if kind == 'touchEnd' else [{'x': x, 'y': y}]})
                order = sorted(first, key=lambda i: first[i]['y']); one, two = order[1], order[2]
                grip(one).scroll_into_view_if_needed(); b = grip(one).bounding_box(); x, y = b['x'] + 80, b['y'] + 20; far = first[two]['h'] * 0.75
                send('touchStart', x, y)
                for n in range(1, 13): send('touchMove', x, y + far * n / 12); page.wait_for_timeout(30)
                page.wait_for_timeout(250); page.screenshot(path=str(out / f'{width}-arrange-held.png')); send('touchEnd')
                got = look('dropped'); expect(got[two]['y'] < got[one]['y'], f'a finger on the bar did not move {one} under {two}')
                spot = None; rows = lambda: [a['id'] for a in sorted(page.evaluate(ARRANGE_AT)['all'], key=lambda a: a['y'])]
                for i in sorted(got, key=lambda i: -got[i]['h']):   # the tallest first: its middle is far from its bar
                    slot(i).evaluate("s => s.scrollIntoView({block: 'center', behavior: 'instant'})"); page.wait_for_timeout(150); spot = slot(i).evaluate(FINGER_AT)
                    if spot and max(spot['up'], spot['down']) >= 150: break
                mark = lambda ok, what: ok or notes.append(f'{width}px: look at this: {what}')   # printed only, until a real browser has shown this step holds
                mark(spot, 'no widget has room for a finger below its bar')
                if spot:
                    was = page.evaluate('scrollY'); before_it = rows(); x, y = spot['x'], spot['y']; way = -1 if spot['down'] >= 150 else 1   # up the screen, or down where the page ends
                    send('touchStart', x, y)
                    for n in range(1, 11): send('touchMove', x, y + way * 20 * n); page.wait_for_timeout(16)
                    send('touchEnd'); page.wait_for_timeout(600); now = page.evaluate('scrollY')
                    notes.append(f"{width}px: a finger on {i} itself, at {round(x)},{round(y)}, scrolled the page from {was} to {now}")
                    mark((was - now) * way >= 80, f'a finger on {i} itself did not scroll the page ({was} to {now})'); mark(rows() == before_it, f'a finger on {i} itself moved a widget')
            page.click(area + '.widgets-arrange-bar button:text-is("Done")'); page.wait_for_selector(area + '.widget-frame', state='detached')
            done = look('done'); page.reload(); page.wait_for_load_state('networkidle')
            page.click('#home-tab', force=True); page.wait_for_load_state('networkidle'); page.wait_for_timeout(1200)
            back = look('reloaded'); near = lambda a, b: all(abs(a[k] - b[k]) <= 60 for k in 'xw')
            expect(set(back) == set(done) and all(near(back[i], done[i]) for i in done) and sorted(back, key=lambda i: (back[i]['y'], back[i]['x'])) == sorted(done, key=lambda i: (done[i]['y'], done[i]['x'])), 'after a reload the widgets are not where they were left')
            page.click(area + '.widgets-customize'); page.click('dialog.widgets-dialog button:has-text("Reset to")'); page.wait_for_timeout(600); page.keyboard.press('Escape'); page.wait_for_timeout(600)
            after = look('reset'); expect(set(after) == set(before) and all(abs(after[i]['w'] - before[i]['w']) <= 2 for i in before), 'the reset page is not as it was')
        except Exception as e:
            problems.append(f'{tag}: stopped early ({type(e).__name__}: {(str(e).strip().splitlines() or [""])[0][:300]})')
        ctx.close()
        arranged.extend(notes); notes = []


# 1.239.0: a card of the board dragged by its ⠿ (static/js/board-arrange.js), once with a mouse and once with a finger: the last waiting task goes
# first, nothing that floats stays behind, and Undo puts it back, also after a reload.
BOARD_LINE = "() => [...document.querySelectorAll('.board-col[data-col=todo] .board-card-wrap')].map(n => n.dataset.id)"


def board_drag_pass(browser, url, out, problems):
    for width, touch in ((1400, False), (390, True)):
        tag = f'{width}px board drag'
        ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme='light' if touch else 'dark', has_touch=touch, is_mobile=touch)
        page = ctx.new_page(); page.set_default_timeout(10000); errors = []
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))

        def look(where):
            checked[0] += 1; page.screenshot(path=str(out / f'{width}-board-{where}.png'))
            for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {p}')
            errors.clear()

        def board():
            page.wait_for_load_state('networkidle'); page.click('#board-tab', force=True); page.wait_for_selector('.board-col[data-col=todo] .ba-grip'); return page.evaluate(BOARD_LINE)

        try:
            page.goto(url); was = board()
            if len(was) < 2: problems.append(f'{tag}: fewer than two waiting tasks to drag'); ctx.close(); continue
            grip = lambda i: page.locator(f'.board-card-wrap[data-id="{i}"] .ba-grip')
            boxes = lambda: (grip(was[-1]).bounding_box(), page.locator(f'.board-card-wrap[data-id="{was[0]}"]').bounding_box())
            grip(was[-1]).scroll_into_view_if_needed(); page.wait_for_timeout(200); a, b = boxes()
            page.evaluate('d => scrollBy(0, d)', (a['y'] + a['height'] + b['y']) / 2 - 450); page.wait_for_timeout(200); a, b = boxes()
            x, y, up = a['x'] + a['width'] / 2, a['y'] + a['height'] / 2, b['y'] + 8
            # The page scrolls by itself within 48 px of the window's edge while a card is held: both ends of the drag stay clear of that.
            if b['y'] < 60 or a['y'] + a['height'] > 840 or min(a['x'], b['x']) < 0 or max(a['x'] + a['width'], b['x'] + b['width']) > width:
                problems.append(f"{tag}: not dragged, the first and the last card do not fit in one window (from {b['y']:.0f} to {a['y'] + a['height']:.0f} px)"); ctx.close(); continue
            if touch:
                cdp = ctx.new_cdp_session(page); send = lambda kind, x=0, y=0: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [] if kind == 'touchEnd' else [{'x': x, 'y': y}]})
                send('touchStart', x, y)
                for n in range(1, 11): send('touchMove', x, y + (up - y) * n / 10); page.wait_for_timeout(30)
            else: page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, up, steps=10)
            page.wait_for_selector('.ba-ghost'); page.wait_for_selector('.ba-landing'); page.wait_for_timeout(150); look('held')
            if touch: send('touchEnd')
            else: page.mouse.up()
            page.wait_for_selector('.toast-action'); page.wait_for_timeout(300); look('dropped')
            want = [was[-1], *was[:-1]]; got = page.evaluate(BOARD_LINE)
            if got != want: problems.append(f'{tag}: the last card was dropped first, and the order is {got} (it was {was})')
            if page.query_selector('.ba-ghost') or page.query_selector('.ba-landing'): problems.append(f'{tag}: what floats while dragging is still there')
            page.click('.toast-action'); page.wait_for_timeout(600); page.reload(); back = board()
            if back != was: problems.append(f'{tag}: after Undo the order is {back}, not {was}')
        except Exception as e:
            problems.append(f'{tag}: stopped early ({type(e).__name__}: {(str(e).strip().splitlines() or [""])[0][:300]})')
        ctx.close()


# 1.240.0: built widgets that open what is behind them, once in a real browser: advisory, its notes are printed and never fail the check.
def widgets_pass(browser, url, out):
    for width, scheme in ((1400, 'dark'), (390, 'light')):
        page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme=scheme); page.set_default_timeout(10000); notes = []
        try:
            page.on('pageerror', lambda e: notes.append('script error: ' + str(e)))
            page.goto(url); page.wait_for_load_state('networkidle')
            if width == 1400:
                page.evaluate("async () => { const got = await api('widgets_get'); for (const r of got.ready) await api('widget_save', {spec: r.spec, page: 'projects'}); }")
                page.reload(); page.wait_for_load_state('networkidle')
            page.click('#home-tab', force=True); page.wait_for_selector('#widgets-projects .widget-hit'); page.wait_for_timeout(600)
            page.screenshot(path=str(out / f'{width}-widgets.png'), full_page=True); checked[0] += 1
            page.locator('#widgets-projects .widget-hit').last.focus(); page.keyboard.press('Enter'); page.wait_for_selector('dialog.widgets-dialog[open] td')
            page.screenshot(path=str(out / f'{width}-widgets-rows.png')); notes += page.evaluate(PROBE, [MIN_CONTROL, ROWS])
            page.keyboard.press('Escape'); notes.append('back on ' + page.evaluate("String(document.activeElement.getAttribute('class'))"))
            page.locator('#widgets-projects .widget-legend-go').first.click(); page.wait_for_selector('dialog.widgets-dialog[open]')
            page.locator('dialog.widgets-dialog[open] a.widget-go').first.click(); page.wait_for_timeout(600); notes.append('a row led to ' + page.evaluate('location.hash'))
        except Exception as e: notes.append(f'stopped early ({type(e).__name__}: {str(e).strip().splitlines()[0][:200]})')
        page.close(); arranged.extend(f'{width}px widgets: {n}' for n in notes)


def talk_pass(browser, url, out):
    # hub 1.241.0: the conversation page, wide and on a phone: nothing sticks out, and the box to write in is in view. Advisory: printed only.
    for width, height, scheme in ((1400, 900, 'dark'), (390, 740, 'light')):
        page = browser.new_page(viewport={'width': width, 'height': height}, color_scheme=scheme); page.set_default_timeout(10000); notes = []
        try:
            page.on('pageerror', lambda e: notes.append('script error: ' + str(e)))
            page.goto(url); page.wait_for_load_state('networkidle')
            page.evaluate("async () => { if (!(await api('talks_list')).rows.length) await api('talk_send', {message: 'What is new in this project?\\n' + 'A long line of words. '.repeat(40)}) }")
            page.evaluate("location.hash = '#talk'"); page.wait_for_selector('.talk-item'); page.wait_for_timeout(400); page.screenshot(path=str(out / f'{width}-talk-list.png'), full_page=True)
            page.locator('.talk-item').first.click(); page.wait_for_selector('.talk-turn'); page.wait_for_timeout(600); page.screenshot(path=str(out / f'{width}-talk.png')); checked[0] += 2
            notes += page.evaluate(PROBE, [MIN_CONTROL, ROWS])
            box = page.locator('.talk-box').bounding_box()
            if not box or box['y'] + box['height'] > height + 1 or box['y'] < 0: notes.append(f'the box to write in is not in view: {box}')
            if width == 390 and page.is_visible('.talk-side'): notes.append('the list shows beside an open conversation')
            page.fill('.talk-box textarea', 'A thought not sent yet'); page.reload(); page.wait_for_selector('.talk-turn')
            if page.input_value('.talk-box textarea') != 'A thought not sent yet': notes.append('the draft is gone after a reload')
            page.fill('.talk-box textarea', '')
            page.evaluate("location.hash = '#talk/ask-hub'"); page.wait_for_selector('.askhub-form'); page.fill('.askhub-form textarea', 'What is new in this project?'); page.click('.askhub-form button[type=submit]')   # hub 1.252.0
            page.wait_for_selector('.askhub-question'); page.wait_for_timeout(600); page.screenshot(path=str(out / f'{width}-ask-hub.png'), full_page=True); checked[0] += 1; notes += page.evaluate(PROBE, [MIN_CONTROL, ROWS])
            if page.locator('.askhub-source').count():
                page.locator('.askhub-source').first.click(); page.wait_for_selector('.askhub-sheet[open]'); page.wait_for_timeout(500); page.screenshot(path=str(out / f'{width}-ask-hub-source.png'))
        except Exception as e: notes.append(f'stopped early ({type(e).__name__}: {str(e).strip().splitlines()[0][:200]})')
        page.close(); arranged.extend(f'{width}px talk: {n}' for n in notes)


def glass_pass(browser, url, out, problems):
    for width in WIDTHS:
        for scheme in SCHEMES:
            page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme=scheme)
            page.add_init_script('(look => { for (const [k, v] of Object.entries(look)) localStorage.setItem(k, v); })(' + json.dumps(GLASS_LOOK) + ')')
            errors = []
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
            page.on('dialog', lambda d: d.dismiss())
            page.goto(url); page.wait_for_load_state('networkidle')

            def check(where):
                checked[0] += 1
                page.wait_for_timeout(250)
                tag = f'{width}px {scheme} see-through {where}'
                page.screenshot(path=str(out / f'{width}-{scheme}-glass-{where}.png'), full_page=True)
                for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag}: {p}')
                errors.clear()

            tag = f'{width}px {scheme} see-through'
            if page.evaluate('document.documentElement.dataset.glass') != 'strong': problems.append(f'{tag}: html[data-glass] is not set from the saved choice')
            if page.evaluate(ALPHA, 'aside') >= 1: problems.append(f'{tag}: the sidebar is solid with See-through set to Strong')
            check('projects')
            if page.is_visible('#settings-tab'): page.click('#settings-tab')
            else: page.click('#settings-toggle'); page.click('#settings-all')
            page.wait_for_load_state('networkidle'); check('settings')
            page.evaluate('window.aihubColours.open("glass")'); page.wait_for_selector('#palette-dialog[open]')
            if page.evaluate("document.activeElement && document.activeElement.dataset.glass") != 'strong': problems.append(f'{tag}: the Colours dialog did not open on the see-through choice')
            check('colours-dialog')
            page.click('#palette-dialog .actions button')
            try:
                page.emulate_media(contrast='more')
                if page.evaluate(ALPHA, 'aside') < 1: problems.append(f'{tag}: the sidebar stays see-through when the system asks for more contrast')
            except TypeError:
                pass   # an older Playwright without the contrast option
            page.close()


def tablet_pass(browser, url, out):
    """1.213.0: the main views once more at one tablet width, dark and light: Home, each view, the Settings page (opened from the rail's
    Settings menu) and one project. ADVISORY: what it finds is returned as notes, which main() prints with a prefix; nothing here is added
    to the problems that fail the check, and nothing here can stop the check: an error ends that scheme's pass with a note. No tab sweep and
    no pop-ups, so it adds little time; a step that hangs gives up after 10 seconds."""
    notes, views = [], 0
    for scheme in SCHEMES:
        page = None
        try:
            page = browser.new_page(viewport={'width': TABLET_WIDTH, 'height': 900}, color_scheme=scheme)
            page.set_default_timeout(10000)
            errors = []
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
            page.on('dialog', lambda d: d.dismiss())
            page.goto(url); page.wait_for_load_state('networkidle')

            def check(where):
                page.wait_for_timeout(250)
                page.screenshot(path=str(out / f'{TABLET_WIDTH}-{scheme}-{where}.png'), full_page=True)
                found = page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors
                errors.clear()
                return [f'{TABLET_WIDTH}px {scheme} {where}: {p}' for p in found]

            for view in ('home',) + VIEWS:
                if not page.query_selector(f'#{view}-tab'): continue   # a portal with no Home
                page.click(f'#{view}-tab', force=True); page.wait_for_load_state('networkidle')
                notes += check(view); views += 1
            wide = page.evaluate("(() => { const s = document.getElementById('sidebar'); return s ? Math.round(s.getBoundingClientRect().width) : 0; })()")
            if wide > 80: notes.append(f'{TABLET_WIDTH}px {scheme}: the sidebar is {wide}px wide, not a rail of icons')
            page.click('#settings-toggle'); page.click('#settings-all'); page.wait_for_load_state('networkidle')
            notes += check('settings'); views += 1
            page.click('#projects-tab', force=True); page.wait_for_load_state('networkidle')
            page.click('.card >> nth=0'); page.wait_for_load_state('networkidle')
            notes += check('project-overview'); views += 1
        except Exception as e:
            notes.append(f'{TABLET_WIDTH}px {scheme}: this pass stopped early ({type(e).__name__}: {(str(e).strip().splitlines() or [""])[0][:200]})')
        finally:
            try:
                if page: page.close()
            except Exception: pass
    return notes, views


def advisory_lines(notes, views):
    """The lines main() prints for the tablet pass: a summary, then each note, every line with the advisory prefix."""
    if not notes and not views: return [f'{ADVISORY}the {TABLET_WIDTH} px pass did not run.']
    if not notes: return [f'{ADVISORY}{TABLET_WIDTH} px, {views} views, nothing to report. This pass never fails the check.']
    return [f'{ADVISORY}{TABLET_WIDTH} px, {len(notes)} note(s) in {views} views. They do not fail the check.'] + [ADVISORY + n for n in notes]


def advise(out):
    """Print the tablet pass's lines (the first 16; all of them go in tablet-advisory.txt beside the screenshots). Never raises and never
    changes the result."""
    try:
        lines = advisory_lines(tablet['notes'], tablet['views'])
        shown = [l[:300] for l in lines[:16]]
        if len(lines) > len(shown): shown.append(f'{ADVISORY}... and {len(lines) - len(shown)} more in {out / "tablet-advisory.txt"}')
        print('\n'.join(shown), flush=True)
        (out / 'tablet-advisory.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    except Exception as e:
        try: print(f'{ADVISORY}could not be reported ({type(e).__name__})', flush=True)
        except Exception: pass


def run(out, chromium):
    from playwright.sync_api import sync_playwright
    tmp = Path(tempfile.mkdtemp(prefix='aihub-layout-'))
    port = free_port()
    srv, store, server = start_hub(tmp, port)
    problems = []
    try:
        seed(store, server)
        url = f'http://127.0.0.1:{port}/'
        with sync_playwright() as pw:
            browser = pw.chromium.launch(**({'executable_path': chromium} if chromium else {}))
            checked[0] = 0
            for width in WIDTHS:
                for scheme in SCHEMES:
                    page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme=scheme)
                    errors = []
                    page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
                    page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
                    page.on('response', lambda r: errors.append(f'HTTP {r.status} for {r.url}') if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
                    page.on('dialog', lambda d: d.dismiss())
                    page.goto(url); page.wait_for_load_state('networkidle')

                    def check(where):
                        checked[0] += 1
                        page.wait_for_timeout(250)
                        tag = f'{width}px {scheme} {where}'
                        page.screenshot(path=str(out / f'{width}-{scheme}-{where}.png'), full_page=True)
                        for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag}: {p}')
                        errors.clear()

                    def subtabs(bar, where):
                        # Every tab after the first of a tab bar (static/js/settings-page.js), each checked on its own.
                        for key in page.eval_on_selector_all(f'#{bar} [role=tab]', 'bs => bs.slice(1).filter(b => !b.hidden).map(b => b.dataset.tab)'):
                            page.click(f'#{bar}-{key}'); page.wait_for_load_state('networkidle'); check(f'{where}-{key}')

                    for view in VIEWS:
                        page.click(f'#{view}-tab', force=True); page.wait_for_load_state('networkidle'); check(view)
                        subtabs(f'{view}-tabs', view)

                    # 1.74.0: the breakdowns that open in a pop-up (static/js/settings-page.js): the Status figures (Status is the last view
                    # above), the Memories buttons and a computer's Details on Connect devices, each opened, checked and closed.
                    def popup(key, where, opener=None):
                        if opener: page.click(opener)
                        else: page.evaluate('k => popupOpen(k)', key)
                        page.wait_for_selector(f'#popup-{key}[open]'); page.wait_for_load_state('networkidle'); check(where)
                        page.click(f'#popup-{key}-close'); page.wait_for_selector(f'#popup-{key}:not([open])', state='attached')

                    popup('tasks', 'status-popup-tasks', '#status-grid .stat-pop[aria-haspopup] >> nth=0')
                    for key in ('handoffs', 'limits', 'usage-days', 'usage-cost'):
                        popup(key, 'status-popup-' + key)
                    # 1.114.0: the weekly digest's past digests, from its button on the Status page.
                    page.wait_for_selector('#weekly-digest-past')
                    popup('weekly-digest', 'status-popup-weekly-digest', '#weekly-digest-past')
                    # 1.75.0: the removal guard for several projects, from the button on the Projects page (the seed guards one project).
                    page.click('#projects-tab', force=True); page.wait_for_load_state('networkidle')
                    popup('removal-bulk', 'projects-popup-removal-bulk', '#removal-bulk-open')
                    page.click('#memories-tab', force=True); page.wait_for_load_state('networkidle')
                    popup('memory-add', 'memories-popup-add', '#memory-add-open')
                    popup('memory-tidy', 'memories-popup-tidy', '#memory-tidy-open')
                    page.click('#connections-tab', force=True); page.wait_for_load_state('networkidle')
                    page.click('#connections-tabs-computers'); page.wait_for_load_state('networkidle')
                    popup('computer', 'connections-popup-computer', '#tokens .token-row .row-actions button:has-text("Details") >> nth=0')
                    # The Settings page: from the phone's section list, or the sidebar's Settings menu.
                    if page.is_visible('#settings-tab'): page.click('#settings-tab')
                    else: page.click('#settings-toggle'); page.click('#settings-all')
                    page.wait_for_load_state('networkidle'); check('settings')
                    subtabs('settings-tabs', 'settings')
                    # 1.115.0: each long Settings tab's parts (its submenu), every part after the first checked on its own.
                    for tab in page.eval_on_selector_all('#settings-tabs [role=tab]', 'bs => bs.filter(b => !b.hidden).map(b => b.dataset.tab)'):
                        if not page.query_selector(f'#settings-sub-{tab}'): continue
                        page.click(f'#settings-tabs-{tab}'); page.wait_for_load_state('networkidle')
                        subtabs(f'settings-sub-{tab}', f'settings-{tab}')
                    # 1.80.0: the weekly memory check's past checks, from its button on Settings, Skills and memories.
                    page.click('#settings-tabs-skills'); page.wait_for_selector('#memory-check-past')
                    popup('memory-check', 'settings-popup-memory-check', '#memory-check-past')
                    page.click('#projects-tab', force=True); page.wait_for_load_state('networkidle')
                    page.click('.card >> nth=0'); page.wait_for_load_state('networkidle')
                    for tab in DETAIL_TABS:
                        page.click(f'#tab-{tab}'); page.wait_for_load_state('networkidle'); check('project-' + tab)
                    # The restore preview and the side-by-side diff (hub 1.35.0): open revision 1, preview its restore, open the changed file and,
                    # where the window is wide enough to offer it, flip to side by side.
                    # The sample project by name: the first card is the newest project, which has no revisions.
                    page.click('#projects-tab', force=True); page.wait_for_load_state('networkidle')
                    page.click('#project-list .card:has-text("Layout check project") >> nth=0'); page.wait_for_load_state('networkidle')
                    page.click('#tab-history'); page.click('#history .rev-link:text-is("Revision 1")'); page.wait_for_load_state('networkidle')
                    page.click('#restore-revision'); page.wait_for_selector('#diff-dialog[open]')
                    page.wait_for_selector('#diff-paths .diff-row .diff-one'); check('restore-preview')   # 1.68.0: each file has its own Restore (not pressed here: the project is reused)
                    page.click('#diff-paths .file >> nth=0'); page.wait_for_selector('#diff-file:not([hidden])'); check('restore-preview-file')
                    if page.is_visible('#diff-file .diff-flip'):
                        page.click('#diff-file .diff-flip'); page.wait_for_selector('#diff-file .sbs'); check('diff-side-by-side')
                    page.click('#close-diff')
                    page.close()
            glass_pass(browser, url, out, problems)
            home_pass(browser, url, out, problems)
            try: tablet['notes'], tablet['views'] = tablet_pass(browser, url, out)   # advisory: never part of problems
            except Exception as e: tablet['notes'], tablet['views'] = [f'the pass did not run ({type(e).__name__})'], 0
            arrange_pass(browser, url, out, problems)
            board_drag_pass(browser, url, out, arranged)   # advisory the first time it runs: printed, never part of problems
            widgets_pass(browser, url, out)
            talk_pass(browser, url, out)
            browser.close()
    finally:
        srv.should_exit = True
        shutil.rmtree(tmp, ignore_errors=True)
    return problems


def report(out, head, lines):
    """Keep the result where a deploy can still find it: problems.txt next to the screenshots, and the start of it on stderr, because
    callers may keep only the end of the output (the eg-server deploy's task result keeps its last 8000 characters)."""
    try: (out / 'problems.txt').write_text('\n'.join([head, *('  ' + l for l in lines)]) + '\n', encoding='utf-8')
    except OSError as e: print(f'(could not write {out / "problems.txt"}: {e})', file=sys.stderr)
    if lines:
        shown = lines[:40]
        print('\n'.join([head, *('  ' + l for l in shown)] + ([f'  ... and {len(lines) - len(shown)} more in {out / "problems.txt"}'] if len(lines) > len(shown) else [])),
              file=sys.stderr, flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', type=Path, help='folder for the screenshots (default: a new temporary folder)')
    ap.add_argument('--chromium', help='Chromium executable (default: AIHUB_CHROMIUM, chromium on PATH, else Playwright\'s own)')
    a = ap.parse_args()
    try:
        import playwright, uvicorn  # noqa: F401
    except ImportError as e:
        print(f'Portal layout check cannot run here: {e.name} is not installed (pip install playwright uvicorn)'); return 2
    out = (a.out or Path(tempfile.mkdtemp(prefix='aihub-layout-shots-'))).resolve(); out.mkdir(parents=True, exist_ok=True)
    try: problems = run(out, find_chromium(a.chromium))
    except Exception as e:
        if 'Executable doesn' in str(e) or 'executable' in str(e).lower() and 'chromium' in str(e).lower():
            print('Portal layout check cannot run here: no Chromium (install one, or run: playwright install chromium)'); return 2
        import traceback
        report(out, 'Portal layout check CRASHED:', traceback.format_exc().splitlines())
        raise
    for n in arranged: print('advisory (arrange): ' + n[:420], flush=True)
    advise(out)   # the tablet pass's notes first, so the result below stays the last thing printed (callers may keep only the end)
    views = checked[0]
    if problems:
        head = f'Portal layout check FAILED: {len(problems)} problem(s) in {views} views. Screenshots: {out}'
        print(head)
        for p in problems: print('  ' + p)
        report(out, head, problems)
        return 1
    head = f'Portal layout check passed: {views} views, no problems. Screenshots: {out}'
    print(head)
    report(out, head, [])
    return 0

if __name__ == '__main__':
    sys.exit(main())
