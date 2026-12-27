#!/usr/bin/env python3
"""Portal layout check: start a disposable hub with sample data, open every view in headless Chromium and fail on what tests cannot see.

Checked at 2560 px (wide), 1400 px and 390 px, in dark and light: page and console errors, failed requests, sideways scrolling, form controls squeezed below a
usable width or pushed off screen, and overlapping controls in a row. Every tab is opened: a view's own tabs (Connect devices, Skills), the Settings page's
tabs and a project's tabs. Screenshots of every view go to --out (default: a temporary folder).

One tablet width (900 px, hub 1.213.0) is looked at as well, the main views only, and that pass is ADVISORY: what it finds is printed with
the prefix "advisory (tablet): " and kept in tablet-advisory.txt beside the screenshots, and it never changes the exit status.

Since hub 1.303.0 the work is split in parts that run side by side, each in a process with a hub and a browser of its own (PARTS), because the deploy gives
the whole check 15 minutes. The views at each width and the older passes must finish; a newer pass that is still going when BUDGET is over is
stopped and said so, and does not fail the check. `--part NAME` runs one of them alone.

Needs the hub's requirements plus Playwright (`pip install playwright`) and a Chromium: either Playwright's own (`playwright install chromium`)
or a system one (found on PATH, or given with --chromium / AIHUB_CHROMIUM). Exit status 0 = passed, 1 = layout problems, 2 = cannot run here.
Run from anywhere: it changes to the repository root. Nothing outside its temporary folders is touched.
"""
import argparse, hashlib, json, os, shutil, signal, socket, subprocess, sys, tempfile, threading, time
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
  const menu = e => e.closest('.hc-menu, [role=menu], [popover]');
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
      if (menu(items[i]) !== menu(items[j])) continue;   // 1.306.1: an open menu lies over the buttons behind it, as it should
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


# 1.194.1: Home, also at the width a phone in desktop mode gives (980 px, the sidebar beside it): no row's title is squeezed (a project name
# used to wrap one letter per line). 1.285.0: every part of Home is a widget and none is empty; then what opens over it: the notification pane
# with its parts, Add widget, and the file explorer with a project and a file in it.
HOME_WIDTHS = (980,) + WIDTHS
HOME_PROBE = r'''() => {
  const out = [], box = document.querySelector('#widgets-projects');
  if (!box) return ['Home has no widgets'];
  for (const id of ['calm-attention', 'calm-continue', 'calm-progress', 'calm-recent', 'calm-system']) if (!box.querySelector(`[data-widget-id="${id}"] > .home-widget`)) out.push(`Home starts without ${id}`);
  for (const s of box.querySelectorAll('.widget-slot:not([data-widget-off])')) if (s.getBoundingClientRect().height < 40) out.push(`the widget ${s.dataset.widgetId} shows nothing`);
  if (document.querySelector('#home-overview')?.childElementCount) out.push('Home shows something that is no widget');
  for (const s of box.querySelectorAll('.home-row > span:first-child')) {
    const r = s.getBoundingClientRect();
    if (r.width > 0 && r.width < 96) out.push(`a Home row's title "${s.textContent.trim().slice(0, 30)}" is squeezed to ${Math.round(r.width)}px`);
  }
  return out;
}'''


# 1.285.2: the file explorer between the phone and the desktop, with the menu as icons and whole: a name is never squeezed (one letter per line on a
# phone in desktop mode), no heading runs into the next, and the box to find something keeps room to type.
EXPLORER_WIDTHS = (600, 700, 780, 860, 980, 1100, 1280)
EXPLORER_PROBE = r'''() => {
  const out = [], seen = n => n.getClientRects().length > 0, rows = [...document.querySelectorAll('.fx-row')].filter(seen);
  if (!rows.length) return ['the explorer shows no row'];
  for (const r of rows) { const n = r.querySelector('.fx-name').getBoundingClientRect();
    if (n.width < 130) out.push(`the name "${r.querySelector('.fx-name').textContent.slice(0, 30)}" is squeezed to ${Math.round(n.width)}px`); }
  for (const bar of [...document.querySelectorAll('.fx-cols')].filter(seen)) { const all = [...bar.children].filter(seen);
    for (const c of all) if (c.scrollWidth > c.clientWidth + 1) out.push(`the heading "${c.textContent}" does not fit its ${c.clientWidth}px`);
    for (let i = 1; i < all.length; i++) if (all[i - 1].getBoundingClientRect().right > all[i].getBoundingClientRect().left + 1) out.push(`the heading "${all[i - 1].textContent}" runs into "${all[i].textContent}"`); }
  for (const f of [...document.querySelectorAll('.fx-tools input')].filter(seen)) if (f.offsetWidth < 140) out.push(`the find box is ${f.offsetWidth}px wide`);
  return [...new Set(out)].slice(0, 8);
}'''


# 1.286.0: the main menu keeps some pages under More: opened first, so that every page's entry can be pressed.
MENU_OPEN = "() => { const m = document.getElementById('more-tab'); if (m && m.getAttribute('aria-expanded') !== 'true') m.click(); }"


def explorer_pass(browser, url, out, problems):
    page = browser.new_page(viewport={'width': 980, 'height': 1400}, color_scheme='dark'); page.set_default_timeout(10000); errors = []
    page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
    page.on('dialog', lambda d: d.dismiss())
    page.goto(url); page.wait_for_load_state('networkidle')
    page.evaluate(MENU_OPEN)

    def look(where):
        for full in (True, False):
            page.evaluate("f => { if (f) document.documentElement.dataset.sidebar = 'full'; else delete document.documentElement.dataset.sidebar; }", full)
            for width in EXPLORER_WIDTHS:
                page.set_viewport_size({'width': width, 'height': 1400}); page.wait_for_timeout(120); checked[0] += 1
                tag = f"{width}px explorer {where}, {'whole menu' if full else 'icons'}"
                if width in (700, 980): page.screenshot(path=str(out / f"{width}-{'full' if full else 'rail'}-explorer-{where}.png"))
                for p in page.evaluate(EXPLORER_PROBE) + errors: problems.append(f'{tag}: {p}')
                errors.clear()
    try:
        page.click('#projects-tab', force=True); page.wait_for_load_state('networkidle')
        page.click('#projects-view .fx-modes button >> nth=1'); page.wait_for_selector('#hub-explorer .fx-row'); look('projects')
        page.click('#hub-explorer .fx-row >> nth=0'); page.wait_for_selector('#hub-explorer .fx-extra:not([hidden])'); page.wait_for_timeout(400); look('folder')
        page.click('#hub-explorer .fx-extra button:has-text("Open project")'); page.wait_for_load_state('networkidle')
        page.click('#tab-files'); page.wait_for_selector('#pane-files .fx-row'); look('project')
    except Exception as e: problems.append(f'explorer: {type(e).__name__}: {why(e)}')
    finally: page.close()


HOME_DRAWN = '#widgets-projects .widget-slot > .home-widget'


def home_pass(browser, url, out, problems):
    for width in HOME_WIDTHS:
        page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme='dark')
        errors = []
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('dialog', lambda d: d.dismiss())
        page.goto(url); page.wait_for_load_state('networkidle')
        page.evaluate(MENU_OPEN)
        tag = f'{width}px dark home'
        if not page.query_selector('#home-tab'):
            page.close(); continue   # a portal with no Home
        page.click('#home-tab', force=True); page.wait_for_load_state('networkidle')
        try: page.wait_for_selector(HOME_DRAWN, timeout=15000)
        except Exception:
            problems.append(f'{tag}: Home did not draw'); page.close(); continue
        checked[0] += 1
        page.wait_for_timeout(250)
        page.screenshot(path=str(out / f'{width}-dark-home.png'), full_page=True)
        for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + page.evaluate(HOME_PROBE) + errors: problems.append(f'{tag}: {p}')
        errors.clear()

        def step(name, doing, wait_for):
            try:
                doing(); page.wait_for_selector(wait_for, timeout=10000); page.wait_for_timeout(350); checked[0] += 1
                page.screenshot(path=str(out / f'{width}-dark-home-{name}.png'))
                for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag}, {name}: {p}')
            except Exception as e: problems.append(f'{tag}, {name}: {type(e).__name__}: {why(e)}')
            errors.clear()
        step('pane', lambda: page.click('#hub-tool-bell', force=True), '#recent-messages:not([hidden]) #notes-seen')
        for part in ('next', 'messages', 'seen'): step('pane-' + part, lambda: page.click('#notes-tab-' + part), f'#notes-{part}:not([hidden])')
        page.keyboard.press('Escape')
        step('picker', lambda: page.click('.home-bar .widgets-add'), 'dialog.widgets-dialog[open] .widget-picks')
        step('picker-found', lambda: page.fill('dialog.widgets-dialog input[type=search]', 'queue'), 'dialog.widgets-dialog .widget-picks li:not([hidden])')
        page.keyboard.press('Escape'); page.keyboard.press('Escape')
        step('explorer', lambda: page.click('#home-explorer'), '.fx-row')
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
            page.evaluate(MENU_OPEN)
            page.click('#home-tab', force=True); page.wait_for_load_state('networkidle')
            page.wait_for_selector(HOME_DRAWN); area = '#widgets-projects '
            before = look('before', 4500)   # a panel with nothing to show says so four seconds after the page opened
            page.click('.home-bar .widgets-arrange'); page.wait_for_selector(area + '.widget-frame')
            first = look('open'); expect(set(first) >= {'calm-attention', 'calm-continue', 'calm-progress', 'calm-recent', 'calm-system'}, f'not every widget has its bar ({sorted(first)})')
            slot = lambda i: page.locator(f'{area}[data-widget-id="{i}"]')
            grip = lambda i: slot(i).locator('.widget-grip')
            if not touch:
                held = 'calm-system'; grip(held).scroll_into_view_if_needed(); b = grip(held).bounding_box(); top = lambda: page.locator(area + '.widgets-grid').bounding_box()['y']
                page.mouse.move(b['x'] + 60, b['y'] + 12); page.mouse.down(); page.mouse.move(b['x'] + 60, b['y'] - 60, steps=6)
                for _ in range(250):   # near the top edge the page scrolls by itself until Home's top is in reach: a slow computer needs its time. The top of the page, not its first widget: that one makes room and moves away
                    if top() > 60: break
                    page.mouse.move(b['x'] + 60, 20); page.wait_for_timeout(60)
                for _ in range(2): page.mouse.move(b['x'] + 60, top() + 6, steps=8); page.wait_for_timeout(120)   # twice: it may have scrolled on
                expect(page.locator(area + '.widget-landing').count() == 1, 'no box shows where the widget lands')
                page.screenshot(path=str(out / f'{width}-arrange-held.png'))
                page.mouse.up()
                got = look('dropped'); expect(got[held]['y'] < got['calm-continue']['y'], 'a widget dropped at the top did not land there')
                h = slot(held).locator('.widget-handle.at-se'); h.scroll_into_view_if_needed(); b = h.bounding_box(); x, y = b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
                page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x - got[held]['w'] / 2, y - 60, steps=10); page.mouse.up()
                small = look('resized'); expect(width < 1000 or small[held]['w'] < got[held]['w'] * 0.7, f"dragging the corner left {small[held]['w']}px of {got[held]['w']}px")
                grip('calm-attention').focus()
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
            page.click('.home-bar .widgets-customize'); page.click('dialog.widgets-dialog button:has-text("Reset to")'); page.wait_for_timeout(600); page.keyboard.press('Escape'); page.wait_for_timeout(600)
            after = look('reset'); expect(set(after) == set(before) and all(abs(after[i]['w'] - before[i]['w']) <= 2 for i in before), 'the reset page is not as it was')
        except Exception as e:
            problems.append(f'{tag}: stopped early ({type(e).__name__}: {why(e)})')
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
            problems.append(f'{tag}: stopped early ({type(e).__name__}: {why(e)})')
        ctx.close()


# 1.240.0: built widgets that open what is behind them, once in a real browser: advisory, its notes are printed and never fail the check.
def widgets_pass(browser, url, out):
    for width, scheme in ((1400, 'dark'), (390, 'light')):
        page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme=scheme); page.set_default_timeout(10000); notes = []
        try:
            page.on('pageerror', lambda e: notes.append('script error: ' + str(e)))
            page.goto(url); page.wait_for_load_state('networkidle')
            page.evaluate(MENU_OPEN)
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
            # hub 1.306.2: a widget switched off and on again twice, the pop-up closed between: each message shows, none is an error, and a reload keeps the choice
            page.evaluate("location.hash = '#projects'"); page.click('#home-tab', force=True); page.wait_for_selector(HOME_DRAWN); quiet = True
            for on in ('false', 'true', 'false', 'true'):
                page.click('.home-bar .widgets-add'); card = page.locator('dialog.widgets-dialog[open] .widget-ready-one[aria-pressed]').first; name = card.locator('strong').inner_text()
                card.click(); page.wait_for_selector(f'#notice .toast-text:text-is("{name} is {"on" if on == "true" else "off"} the page")')
                quiet = quiet and not page.locator('#notice .toast.error').count() and card.get_attribute('aria-pressed') == on
                page.keyboard.press('Escape'); page.wait_for_selector('dialog.widgets-dialog:not([open])', state='attached'); page.wait_for_timeout(300); quiet = quiet and page.locator('main #notice, body > #notice').count() == 1
                page.reload(); page.wait_for_load_state('networkidle'); page.click('#home-tab', force=True); page.wait_for_selector(HOME_DRAWN)
            notes.append('switching widgets on and off is ' + ('as expected' if quiet else 'NOT AS EXPECTED'))
        except Exception as e: notes.append(f'stopped early ({type(e).__name__}: {str(e).strip().splitlines()[0][:200]})')
        page.close(); arranged.extend(f'{width}px widgets: {n}' for n in notes)


def talk_pass(browser, url, out):
    # hub 1.241.0: the conversation page, wide and on a phone: nothing sticks out, and the box to write in is in view. Advisory: printed only.
    for width, height, scheme in ((1400, 900, 'dark'), (390, 740, 'light')):
        page = browser.new_page(viewport={'width': width, 'height': height}, color_scheme=scheme); page.set_default_timeout(10000); notes = []
        try:
            page.on('pageerror', lambda e: notes.append('script error: ' + str(e)))
            page.goto(url); page.wait_for_load_state('networkidle')
            page.evaluate(MENU_OPEN)
            page.evaluate("async () => { if (!(await api('talks_list')).rows.length) await api('talk_send', {message: 'What is new in this project?\\n' + 'A long line of words. '.repeat(40)}) }")
            page.evaluate("location.hash = '#talk'"); page.wait_for_selector('.talk-item'); page.wait_for_timeout(400); page.screenshot(path=str(out / f'{width}-talk-list.png'), full_page=True)
            wide = page.evaluate("[...document.querySelectorAll('.talk-list .talk-item')].filter(b => b.getBoundingClientRect().width > b.closest('.talk-list').clientWidth + 1 || b.firstElementChild.getBoundingClientRect().left - b.getBoundingClientRect().left > 14).length")   # 1.323.0
            if wide: notes.append(f'{wide} rows of the list are wider than it, or centred')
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


# 1.292.0: quick notes (static/js/quick-notes.js), once as a person uses them: q, write, Keep, Sort and More, the widget, and what a phone shares to the installed app.
# Script errors and the checks of the page go to problems; what this pass expected and did not see is printed only, with a line that says how it looked.
NOTES_AT = r'''() => { const d = document.getElementById('qn-dialog'), b = d.getBoundingClientRect(), bad = [], n = e => (e.textContent || e.id || e.tagName).trim().slice(0, 30);
  if (b.left < -1 || b.right > innerWidth + 1 || b.top < -1 || b.bottom > innerHeight + 1) bad.push(`the pop-up leaves the window (${Math.round(b.left)}..${Math.round(b.right)} of ${innerWidth}, ${Math.round(b.top)}..${Math.round(b.bottom)} of ${innerHeight})`);
  const body = d.querySelector('.dialog-body'); if (body.scrollWidth > body.clientWidth + 1) bad.push(`the pop-up scrolls sideways (${body.scrollWidth} in ${body.clientWidth})`);
  for (const e of d.querySelectorAll('button, select, input, textarea')) { const r = e.getBoundingClientRect(); if (r.width && r.height && !e.closest('[hidden], .toast') && (r.left < b.left - 1 || r.right > b.right + 1)) bad.push(`"${n(e)}" sticks out of the pop-up (${Math.round(r.left)}..${Math.round(r.right)})`); }
  const small = matchMedia('(pointer: coarse)').matches ? [...d.querySelectorAll('button')].filter(e => { const r = e.getBoundingClientRect(); return r.height && r.height < 32; }).map(n) : [];
  const box = id => { const r = document.getElementById(id).getBoundingClientRect(); return `${Math.round(r.left)},${Math.round(r.top)} ${Math.round(r.width)}x${Math.round(r.height)}`; };
  return {bad, saw: `pop-up ${Math.round(b.width)}x${Math.round(b.height)}, text ${box('qn-text')}, Keep ${box('qn-keep')}, project ${box('qn-project')}, ${d.querySelectorAll('#qn-list > li').length} notes`, small}; }'''


def why(e):
    """The first line of an error, and of a press that was not possible also what stood in the way."""
    lines = [l.strip(" -") for l in str(e).strip().splitlines()] or [""]; seen = []
    for l in lines[1:]:
        if any(w in l for w in ("waiting for locator", "intercepts pointer", "is not visible", "is not enabled", "not stable", "outside of the viewport", "strict mode")) and l not in seen: seen.append(l)
    return " | ".join([lines[0][:160], *(l[:170] for l in seen[:3])])


def until(page, test, seconds=10):
    """Waits for a test of the page. Not wait_for_function: that one evaluates a string in the page, which the hub's own content policy refuses."""
    for _ in range(int(seconds * 10)):
        if page.evaluate(test): return
        page.wait_for_timeout(100)
    raise TimeoutError('never true: ' + test)


def notes_pass(browser, url, out, problems):
    import base64
    for width, height, scheme, touch in ((1400, 900, 'dark', False), (1400, 900, 'light', False), (980, 740, 'light', True), (980, 740, 'dark', False), (390, 740, 'dark', True), (390, 740, 'light', True)):
        tag = f'{width}px {scheme} quick notes'; page = browser.new_page(viewport={'width': width, 'height': height}, color_scheme=scheme, has_touch=touch); page.set_default_timeout(10000)
        say = lambda t: arranged.append(f'{tag}: {t}')
        try:
            page.on('pageerror', lambda e: problems.append(f'{tag}: script error: {e}'))

            def look(name):
                page.wait_for_timeout(350); checked[0] += 1; page.screenshot(path=str(out / f'{width}-{scheme}-notes-{name}.png'))
                for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]): problems.append(f'{tag}, {name}: {p}')
                got = page.evaluate(NOTES_AT); say(f'{name}: {got["saw"]}' + (f'; low buttons: {got["small"][:4]}' if got['small'] else ''))
                for p in got['bad']: say(f'LOOK AT THIS, {name}: {p}')
            page.goto(url); page.wait_for_load_state('networkidle')
            page.evaluate(MENU_OPEN)
            page.evaluate("async () => { for (const n of (await api('quick_notes_list')).notes) await api('quick_note_remove', {id: n.id}); }")
            page.click('#home-tab', force=True); page.wait_for_load_state('networkidle'); page.keyboard.press('q'); page.wait_for_selector('#qn-dialog[open]'); page.wait_for_timeout(500); look('empty')
            if page.evaluate('document.activeElement.id') != 'qn-text': say('the box to write in does not have the focus')
            if page.evaluate('location.hash') != '#notes': say('the address is ' + page.evaluate('location.hash'))
            page.keyboard.type('Read https://example.com/a-long-address/that-goes-on-and-on-and-on/' + 'x' * 60 + ' before Friday'); page.keyboard.press('Control+Enter'); page.wait_for_selector('#qn-list > li')
            for i in range(11): page.evaluate("i => api('quick_note_add', {text: 'Thought ' + i + ' about the shelf, with some more words so that it takes two lines on a phone'})", i)
            page.set_input_files('#qn-dialog input[type=file]', files=[{'name': 'shelf.png', 'mimeType': 'image/png', 'buffer': base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==')}])
            page.wait_for_selector('#qn-dialog .rf-ready'); page.fill('#qn-text', 'With a picture'); look('files')
            (page.tap if touch else page.click)('#qn-keep'); until(page, "document.querySelectorAll('#qn-list > li').length > 11"); page.wait_for_selector('#qn-list .rf-shown img'); page.wait_for_timeout(300); look('list')
            last = page.locator('#qn-list > li').last; last.scroll_into_view_if_needed(); (last.locator('[data-do=sort]').tap if touch else last.locator('[data-do=sort]').click)(); page.wait_for_timeout(300); look('sort')
            menu = page.evaluate("(() => { const m = [...document.querySelectorAll('#qn-list .hc-menu')].find(x => !x.hidden), r = m && m.getBoundingClientRect(); return m && {left: r.left, right: r.right, top: r.top, bottom: r.bottom, in: [...m.children].map(b => { const q = b.getBoundingClientRect(), n = document.elementFromPoint(q.left + q.width / 2, q.top + q.height / 2); return b.contains(n); })}; })()")
            say(f'Sort opened {menu}')
            page.keyboard.press('Escape')
            if not page.evaluate("document.getElementById('qn-dialog').open"): say('Escape in the menu closed the whole pop-up')
            page.locator('#qn-list > li').first.locator('[data-do=more]').click(); page.locator('#qn-list > li').first.locator('[data-do=pin]').click(); page.wait_for_selector('#qn-list .qn-pinned')
            page.locator('#qn-list > li').first.locator('[data-do=sort]').click(); page.locator('#qn-list > li').first.locator('.hc-menu button').first.click(); page.wait_for_selector('#board-add-dialog[open]'); page.wait_for_timeout(400)
            page.screenshot(path=str(out / f'{width}-{scheme}-notes-board.png')); say('the board box says ' + repr(page.input_value('#board-add-dialog input')[:60]) + ' and has ' + str(page.locator('#board-add-dialog .rf-item').count()) + ' file'); page.keyboard.press('Escape'); page.wait_for_timeout(500)
            page.fill('#qn-text', 'Not kept yet'); page.click('#qn-close'); page.wait_for_selector('#qn-dialog:not([open])', state='attached'); page.wait_for_timeout(500); say('closed at ' + repr(page.evaluate('location.hash')))
            page.goto(url + '#notes'); page.reload(); page.wait_for_selector('#qn-dialog[open]'); page.wait_for_timeout(600)
            if page.input_value('#qn-text') != 'Not kept yet': say('the draft is gone after a reload: ' + repr(page.input_value('#qn-text')))
            page.go_back(); page.wait_for_timeout(700); say('Back: pop-up ' + ('open' if page.evaluate("!!document.querySelector('#qn-dialog[open]')") else 'closed') + ' at ' + repr(page.evaluate('location.hash')))
            if width == 1400 and scheme == 'dark':   # the installed app's share sheet, by hand: the worker answers the POST and the page shows what came
                page.goto(url); page.evaluate("navigator.serviceWorker.register('sw.js', {scope: './'}).then(() => navigator.serviceWorker.ready)"); page.reload(); page.wait_for_load_state('networkidle')
                page.evaluate("""() => { const f = document.createElement('form'); f.id = 'share-try'; f.method = 'POST'; f.action = 'share-note'; f.enctype = 'multipart/form-data';
                  for (const [k, v] of [['title', 'A page'], ['text', ''], ['url', 'https://example.com/shared']]) { const i = document.createElement('input'); i.name = k; i.value = v; f.append(i); }
                  const i = document.createElement('input'); i.type = 'file'; i.name = 'files'; f.append(i); document.body.append(f); }""")
                page.set_input_files('#share-try input[type=file]', files=[{'name': 'shared.txt', 'mimeType': 'text/plain', 'buffer': b'hello'}]); page.evaluate("document.getElementById('share-try').submit()")
                page.wait_for_selector('#qn-from:not([hidden])'); page.wait_for_selector('#qn-dialog .rf-ready'); say('shared: ' + repr(page.input_value('#qn-text')) + ' at ' + page.evaluate('location.hash')); look('shared')
                page.click('#qn-keep'); until(page, "document.getElementById('qn-from').hidden"); page.click('#qn-close')
                page.evaluate("async () => { const s = await api('widgets_get'), l = s.layouts.projects; await api('widget_layout_set', {page: 'projects', layout: {v: l.v, size: l.size || {}, hidden: l.hidden || [], order: [...l.order, 'home-notes'], removed: (l.removed || []).filter(x => x !== 'home-notes'), place: {...l.place, 'home-notes': {x: 0, w: 6, h: 8}}}}); }")
                page.goto(url + '#'); page.reload(); page.wait_for_selector('[data-part=home-notes] .home-row'); page.wait_for_timeout(500); page.screenshot(path=str(out / 'notes-widget.png'), full_page=True)
                for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]): problems.append(f'{tag}, widget: {p}')
                say('the widget shows ' + str(page.locator('[data-part=home-notes] .home-row').count()) + ' notes'); page.evaluate("api('widget_layout_reset', {page: 'projects'})")
        except Exception as e: say(f'stopped early ({type(e).__name__}: {why(e)})')
        finally: page.close()


# 1.295.0: projects in groups (static/js/project-groups.js) as a person uses them: the offer, Sort into groups, the parts as a List and in the Explorer, a part closed and
# moved, and the group, colour and mark in the pop-up of one project. A script error or a control that does not fit stops the release; the rest is told.
GROUPS_AT = r"""() => ({parts: [...document.querySelectorAll('#project-list .pg-part')].map(s => { const r = s.getBoundingClientRect(), b = s.querySelector('.pg-fold'); return [b.dataset.group || '-', s.querySelectorAll('.card').length, b.getAttribute('aria-expanded'), Math.round(r.width) + 'x' + Math.round(r.height)]; }),
  marks: [...document.querySelectorAll('.pg-mark')].filter(n => n.offsetWidth).slice(0, 4).map(n => n.offsetWidth + 'x' + n.offsetHeight + ' ' + getComputedStyle(n).backgroundColor), wide: document.documentElement.scrollWidth - innerWidth})"""


def groups_pass(browser, url, out, problems):
    for width, scheme, touch in ((1400, 'dark', False), (980, 'light', True), (390, 'dark', True), (1400, 'light', False)):
        tag = f'{width}px {scheme} groups'; ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; notes = []
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))

        def look(where):
            page.wait_for_timeout(350); checked[0] += 1; page.screenshot(path=str(out / f'{width}-{scheme}-groups-{where}.png'), full_page=True)
            for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag}, {where}: {p}')
            errors.clear()
        press = lambda s: page.locator(s).first.tap() if touch else page.locator(s).first.click()
        try:
            page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate(MENU_OPEN)
            page.evaluate("""async () => { const was = await api('list_projects'); const mine = was.filter(p => p.name.startsWith('Kestrel')); if (mine.length) { pgKeep({closed: [], order: []}); await api('project_sort_set', {groups: Object.fromEntries(was.map(p => [p.id, '']))}); }
              else for (const n of ['Kestrel lab DNS', 'Kestrel lab backup', 'Kestrel lab media server with a long name', 'Finch thesis', 'Finch notes', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven']) await api('create_project', {name: n}); }""")
            page.reload(); page.wait_for_load_state('networkidle'); page.evaluate(MENU_OPEN); page.click('#projects-tab', force=True); page.wait_for_selector('#pg-offer'); look('offer')
            press('#projects-more'); page.wait_for_selector('#projects-more-menu:not([hidden])'); look('more'); press('#pg-sort-open'); page.wait_for_selector('#pg-dialog[open] .pg-idea'); look('sort')
            notes.append('suggested: ' + ' / '.join(page.eval_on_selector_all('.pg-idea strong', 'l => l.map(n => n.textContent)')))
            press('.pg-idea:has-text("Kestrel") button:has-text("Use")'); page.wait_for_selector('#project-list .pg-part', state='attached'); page.wait_for_timeout(500)
            for n in (0, 1): press(f'#pg-dialog .pg-row:has-text("Finch") >> nth={n}')
            page.fill('#pg-group-sort', 'Study'); look('ticked'); press('.pg-do button[type=submit]'); page.wait_for_timeout(700); page.keyboard.press('Escape'); page.wait_for_selector('#pg-dialog:not([open])', state='attached')
            page.evaluate("""async () => { const p = projects.find(p => p.name === 'Finch thesis'); await api('project_look_set', {project_id: p.id, colour: 'purple', mark: String.fromCodePoint(0x1f426)}); await api('project_look_set', {project_id: projects.find(p => p.name === 'Kestrel lab DNS').id, colour: 'blue', mark: 'KL'}); await refresh(); }""")
            look('list'); notes.append('parts ' + str(page.evaluate(GROUPS_AT)))
            page.locator('.pg-fold').first.focus(); page.keyboard.press('Enter'); page.wait_for_timeout(200)
            if page.locator('.pg-fold').first.get_attribute('aria-expanded') != 'false': notes.append('Enter did not close the first part')
            press('.pg-head .more-menu > button'); page.wait_for_selector('.pg-head .hc-menu:not([hidden])'); look('part-menu'); was = page.eval_on_selector_all('.pg-fold', 'l => l.map(b => b.dataset.group)')
            press('.pg-head .hc-menu:not([hidden]) button:has-text("Move down")'); page.wait_for_timeout(300); now = page.eval_on_selector_all('.pg-fold', 'l => l.map(b => b.dataset.group)')
            if now[:2] != was[1::-1]: notes.append(f'moved down, and the order is {now} (it was {was})')
            press('#projects-view .fx-modes button >> nth=1'); page.wait_for_selector('#hub-explorer .pg-fold'); look('explorer'); press('#projects-view .fx-modes button >> nth=0')
            page.click('#home-tab', force=True); page.wait_for_load_state('networkidle'); look('home')
            page.evaluate("async () => { await openProject(projects.find(p => p.name === 'Finch thesis').id); }"); page.wait_for_load_state('networkidle'); page.evaluate('prOpen()'); page.wait_for_selector('.pr-dialog[open] .pg-colours'); look('edit')
            notes.append('swatches ' + str(page.eval_on_selector_all('.pg-swatch', 'l => l.map(n => { const r = n.getBoundingClientRect(); return Math.round(r.width) + "@" + Math.round(r.top); })')))
        except Exception as e: notes.append(f'stopped early ({type(e).__name__}: {why(e)})')
        problems.extend(f'{tag}: {e}' for e in errors); ctx.close(); arranged.extend(f'{tag}: {n}' for n in notes)


# 1.296.0: Day by day. What the hub says about itself: the squares (how many, how big, how they are coloured), the picked day, and where the parts under them stand.
DAYS_AT = r"""root => { const q = s => [...document.querySelectorAll(root + ' ' + s)], at = n => { const r = n.getBoundingClientRect(); return Math.round(r.left) + ',' + Math.round(r.top) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height); };
  const days = q('.dd-day'); return {days: days.length, first: days.length ? at(days[0]) : '', last: days.length ? at(days[days.length - 1]) : '', map: q('.dd-map').map(at), levels: [0, 1, 2, 3, 4].map(n => q('.dd-l' + n).length + ' ' + (q('.dd-l' + n)[0] ? getComputedStyle(q('.dd-l' + n)[0]).backgroundColor : '-')),
    picked: q('.dd-picked').length, stops: days.filter(d => d.tabIndex === 0).length, months: q('.dd-months span').map(n => n.textContent).join(' '), said: q('.dd-say').map(n => n.textContent), title: q('.dd-title').map(n => n.textContent + ' ' + at(n)), go: q('.dd-go > *').map(at), parts: q('.dd-project').map(n => at(n) + ' ' + n.querySelectorAll('li').length)}; }"""


def online_pass(browser, url, out, problems):
    """1.333.0: Put it online (static/js/online.js, hubweb/online_site.py): the panel, the form and Settings, Security with a page that is up, and the page itself at its own
    address in a real browser: what its script finds when it reaches for the hub. Everything here is told in advisory lines."""
    import base64, store
    from hubstore.db import connect
    host = 'pages.localhost:' + url.split('://', 1)[1].split('/')[0].rsplit(':', 1)[1]; hub = json.dumps(url.rstrip('/'))
    enc = lambda t: base64.b64encode(t.encode()).decode()
    html = ("<!doctype html><title>Garden plan</title><link rel=stylesheet href=style.css><img src='https://tiles.example.org/a.png'><h1 id=h>Garden plan</h1><pre id=o></pre><script>(async()=>{const o={cookie:document.cookie};"
            f"const hub={hub};try{{const r=await fetch(hub+'/api/rpc',{{method:'POST',credentials:'include',headers:{{'Content-Type':'application/json','X-AI-Request':'1'}},body:'{{\"op\":\"list_projects\"}}'}});o.call=r.status}}catch(e){{o.call='refused'}}"
            "try{const r=await fetch('/api/rpc');o.own=r.status}catch(e){o.own='refused'}try{await navigator.serviceWorker.register('/sw.js');o.worker='set up'}catch(e){o.worker='refused'}"
            "const f=document.createElement('iframe');f.src=hub;document.body.append(f);await new Promise(r=>setTimeout(r,800));try{o.frame=f.contentDocument?'read':'closed'}catch(e){o.frame='closed'}document.getElementById('o').textContent=JSON.stringify(o)})()</script>")
    p = store.create_project('Garden with a page online', 'A page anybody can open')['id']
    store.checkpoint(p, 0, 'A page', files={'site/index.html': enc(html), 'site/style.css': enc('h1{color:rgb(1,2,3)}'), 'site/sw.js': enc('1'), 'site/' + 'averyveryverylongunbrokenword' * 3 + '.txt': enc('notes')})
    store.online_hub_set_of(None, host, None); store.online_hub_set_of(True, None, None)
    for name in ('garden-plan', 'garden-old-' + 'x' * 30):
        l = store.online_look_of(p, 'site/index.html', None, None, None, name, '', None); store.online_put_of(p, 'site/index.html', name, l['seen'], True, l['revision'], [r['path'] for r in l['rows'] if r['on']], [], 0, None)
    store.online_down_of(store.online_pages_of(p, None)['pages'][0]['id'], None); store.checkpoint(p, 1, 'Another style', files={'site/style.css': enc('h1{color:red}')}); at = f'http://garden-plan.{host}/'
    for width, scheme, touch in ((1400, 'dark', False), (820, 'light', True), (390, 'light', True), (390, 'dark', True)):
        tag = f'{width}px {scheme} online'; ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(8000); notes = []
        page.on('pageerror', lambda e: notes.append('script error: ' + str(e)))

        def look(where):
            page.wait_for_timeout(300); checked[0] += 1; page.screenshot(path=str(out / f'{width}-{scheme}-online-{where}.png'), full_page=True)
            notes.extend(where + ': ' + str(x) for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]))
        try:
            page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate('async id => { await openProject(id); }', p); page.click('#tab-settings', force=True); page.evaluate('pfAll(true)'); page.wait_for_selector('#online-pages .online-row')
            look('panel'); page.locator('#online-pages button', has_text='Put a page online').first.click(); page.wait_for_selector('.online-form .online-files'); look('form')
            notes.append('the form: ' + ' / '.join(page.inner_text('#online-pages .online-form').split('\n'))[:380])
            page.evaluate("async () => { await openHubSettings('security', 'settings-share-links'); pfAll(true); }"); page.wait_for_selector('#online-hub .online-row', state='attached'); look('security')
            if width == 1400:
                web = ctx.new_page(); web.set_default_timeout(8000); r = web.goto(at); web.wait_for_function("document.getElementById('o').textContent"); notes.append(f"the page: {r.status}, heading {web.evaluate('getComputedStyle(h).color')}, its script found {web.inner_text('#o')}")
                notes.append(f"the check page: {web.goto(f'http://check.{host}/').status}; the page that is down: {web.goto('http://garden-old-' + 'x' * 30 + '.' + host + '/').status}; the hub's health there: {web.goto(at + 'healthz').status}")
        except Exception as e: notes.append(f'stopped early ({type(e).__name__}: {why(e)})')
        ctx.close(); arranged.extend(f'{tag}: {n}' for n in notes)
    with connect() as c:
        for t in ('online_pages', 'online_files'): c.execute(f'DELETE FROM {t}')
    store.online_hub_set_of(None, '', None); store.project_delete(p, p)


def days_pass(browser, url, out, problems):
    import base64, store
    from hubstore.db import connect
    p = store.create_project('Lab notebook', 'Something on many days')['id']; now = time.time()
    for i in range(40): store.checkpoint(p, i, f'Measured run {i + 1} and wrote it down' + (' ' + 'averyveryverylongunbrokenword' * 3 if i == 39 else ''), files={'log.md': base64.b64encode(f'run {i + 1}'.encode()).decode()})
    for i in range(3): store.checkpoint(p, 40 + i, f'Type it once and keep it, part {i + 1} of 3 (step {i + 1})', files={'log.md': base64.b64encode(f'part {i + 1}'.encode()).decode()})
    with connect() as c:
        for i in range(38): c.execute('UPDATE checkpoints SET created=? WHERE project=? AND revision=?', (now - (38 - i) ** 1.6 * 86400, p, i + 1))
    for width, scheme, touch in ((1400, 'dark', False), (980, 'light', True), (390, 'dark', True), (768, 'dark', False), (1400, 'light', False)):
        tag = f'{width}px {scheme} days'; ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; notes = []
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))

        def look(where):
            page.wait_for_timeout(350); checked[0] += 1; page.screenshot(path=str(out / f'{width}-{scheme}-days-{where}.png'), full_page=True)
            for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag}, {where}: {x}')
            errors.clear()

        def saw(where, root):   # a line is cut at 420 characters: two of them
            d = page.evaluate(DAYS_AT, root); keys = list(d)
            for part in (keys[:6], keys[6:]): notes.append(where + ' ' + str({k: d[k][:4] if isinstance(d[k], list) and k != 'levels' else d[k] for k in part}))
        press = lambda s: page.locator(s).first.tap() if touch else page.locator(s).first.click()
        try:
            page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate(MENU_OPEN); page.click('#projects-tab', force=True); page.wait_for_selector('#projects-view .fx-modes .dd-chip')
            press('#projects-view .fx-modes .dd-chip'); page.wait_for_selector('.dd-at-hub .dd-project'); look('today'); saw('today', '.dd-at-hub')
            if page.locator('#project-list').is_visible(): notes.append('the list still shows under the days')
            page.locator('.dd-at-hub .dd-day[tabindex="0"]').focus(); was = page.evaluate('document.activeElement.dataset.day'); page.keyboard.press('ArrowLeft'); page.keyboard.press('ArrowUp'); now_at = page.evaluate('document.activeElement.dataset.day || ""')
            if not now_at or now_at >= was: notes.append(f'the arrows went from {was} to {now_at!r}')
            look('keys'); page.keyboard.press('Enter'); page.wait_for_timeout(500); look('earlier')
            if page.evaluate('ddViews.hub.pick') != now_at: notes.append('Enter did not pick the day ' + now_at)
            press('.dd-at-hub .dd-span button >> nth=1'); page.wait_for_timeout(500); look('week'); saw('week', '.dd-at-hub')
            page.evaluate("ddPick(ddViews.hub, ddViews.hub.counts.today)"); page.wait_for_selector('#dd-copy-hub'); press('#dd-copy-hub'); page.wait_for_selector('#dd-copy-hub-menu:not([hidden])'); look('copy'); page.keyboard.press('Escape')
            press('#projects-view .fx-modes button >> nth=0'); page.wait_for_timeout(200)
            if page.locator('.dd-at-hub').is_visible() or not page.locator('#project-list').is_visible(): notes.append('List did not bring the list back')
            page.evaluate("async id => { await openProject(id); }", p); page.wait_for_load_state('networkidle'); page.click('#tab-history', force=True); page.wait_for_selector('#dd-calendar'); press('#dd-calendar'); page.wait_for_selector('.dd-project .dd-part, .dd-project li', state='attached'); look('project')
            saw('project', '#pane-history .dd'); press('#pane-history .dd .dd-part details>summary'); press('#history .history-parts>details>summary'); look('parts')
            notes.append('a save in parts: ' + page.inner_text('#history .history-parts>.history-head').replace('\n', ' ') + ', ' + page.inner_text('#history .history-parts>details>summary') + f", {page.locator('#history .history-parts .rev-link:visible').count()} revisions open; in the day {page.locator('#pane-history .dd .dd-part details li:visible').count()}")
            page.click('#home-tab', force=True); page.wait_for_load_state('networkidle'); page.evaluate("() => { view('home'); document.getElementById('home-view').prepend(ddWidget()); }")
            page.wait_for_selector('.dd-at-home .dd-day'); look('widget'); saw('widget', '.dd-at-home')
        except Exception as e: notes.append(f'stopped early ({type(e).__name__}: {why(e)})')
        problems.extend(f'{tag}: {e}' for e in errors); ctx.close(); arranged.extend(f'{tag}: {n}' for n in notes)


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
            page.evaluate(MENU_OPEN)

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
            page.evaluate(MENU_OPEN)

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
            notes.append(f'{TABLET_WIDTH}px {scheme}: this pass stopped early ({type(e).__name__}: {why(e)})')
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


LINES_SEEN = r"""sel => { const b = document.querySelector(sel), r = n => n.getBoundingClientRect(), runs = [...b.querySelectorAll('.ww-run')];
  const off = runs.filter(x => { const m = r(x.querySelector('.ww-mark')), l = r(x.querySelector('.ww-line')); return Math.abs(m.top - l.top) > 1 || m.right > l.left + 1; }).length, m = runs[0] && r(runs[0].querySelector('.ww-mark'));
  const c = b.querySelector('.ww-card'), at = b.querySelector('.ww-on');
  return {box: Math.round(r(b).width), runs: runs.length, off, mark: m ? [Math.round(m.width), Math.round(m.height)] : null, names: getComputedStyle(b.querySelector('.ww-name') || b).display, line: Math.round(r(b.querySelector('.ww-line')).height),
    card: c ? [Math.round(r(c).left - r(b).left), Math.round(r(c).width), Math.round(r(c).height)] : null, sideways: b.scrollWidth - b.clientWidth, on: !!at}; }"""


def lines_pass(browser, url, out, problems, store):
    """1.293.0: Who wrote this, Ask for a change here and Tick a box (static/js/who-wrote.js, file-notes.js, md-ticks.js). A page's script errors and PROBE's findings stop
    the release; what the screens should do goes to the advisory list with what was seen."""
    p = store.create_project('Lines check', 'For the layout check')['id']
    py = ['def main():', '    total = 0', '    for n in range(10):', '        total += n', '    return total', '', "print('" + 'long ' * 40 + "')", 'print(main())']
    put = lambda path, text, summary, **kw: store.patch_files(p, store.get_project(p, history=False)['revision'], summary, [{'path': path, 'content': text}], **kw)
    put('app.py', '\n'.join(py) + '\n', 'Start with a sum', prompt='Write a small script that adds the numbers below ten', model='sample-model')
    py[3] = '        total += n * 2'; put('app.py', '\n'.join(py) + '\n', 'Count each twice', prompt='Count each number twice ' + 'averyveryverylongunbrokenword' * 3)
    put('list.md', '# Shopping\n\n- [ ] Milk\n- [ ] Bread\n- [x] Tea\n', 'A list')
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width == 390
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} lines'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(250); page.screenshot(path=str(out / f'{width}-{scheme}-lines-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
            try:
                page.goto(url); page.wait_for_load_state('networkidle')
                page.evaluate("async p => { await openProject(p); showPane('files'); }", p); page.wait_for_load_state('networkidle')
                page.evaluate("async () => { await selectFile('app.py', null); }"); narrow = page.evaluate("document.getElementById('file-dialog').open")
                box, who = ('#file-dialog-body', '#file-dialog-who') if narrow else ('#file-pane-body', '#file-pane-who')
                press = page.tap if touch else page.click
                look('plain'); press(who); page.wait_for_selector(box + ' .ww-run'); look('who'); seen = page.evaluate(LINES_SEEN, box)
                press(box + ' .ww-line >> nth=3'); page.wait_for_selector(box + ' .ww-card'); press(box + ' .ww-card button:has-text("See the change")'); page.wait_for_selector(box + ' .ww-diff:not([hidden])'); look('card'); card = page.evaluate(LINES_SEEN, box)
                words = page.inner_text(box + ' .ww-card')[:60].replace('\n', ' / ')
                page.focus(box + ' .ww-line >> nth=3'); page.keyboard.press('Escape'); page.keyboard.press('ArrowDown'); moved = page.evaluate("document.activeElement.dataset.line || document.activeElement.id || document.activeElement.tagName")
                closed = page.locator(box + ' .ww-card').count() == 0; still = page.is_visible(box)
                press(box + ' .ww-bar button:has-text("Ask for a change")'); page.wait_for_selector(box + ' .ww-ask'); press(box + ' .ww-line >> nth=1'); page.wait_for_selector(box + ' .gv-edit'); press(box + ' .ww-line >> nth=3')
                note = page.inner_text(box + ' .gv-edit label span'); page.fill(box + ' .gv-edit textarea', 'Use sum() here'); look('ask'); press(box + ' .gv-edit button[type=submit]'); page.wait_for_selector(who + '-notes:not([hidden])')
                chip = page.inner_text(who + '-notes'); press(who + '-notes'); page.wait_for_selector('#file-notes-dialog[open]'); look('notes'); press('#file-notes-dialog .primary'); page.wait_for_selector('#board-add-dialog[open]'); look('task')
                detail = page.evaluate("[...document.querySelectorAll('#board-add-dialog textarea')].map(t => t.value).join(' ').includes('app.py, lines 2 to 4')"); page.keyboard.press('Escape'); page.evaluate('fnSave([])')
                arranged.append(f"{tag}: {'dialog' if narrow else 'pane'} {seen}; card {card['card']} \"{words}\"; Escape closed the card {closed}, page still there {still}, Down went to {moved}; \"{note}\", {chip}, in the task {detail}")
                if seen['off'] or seen['runs'] != 3 or seen['sideways'] > 1 or not closed or not still or not detail: arranged.append(f'{tag}: NOT AS EXPECTED, see the line above')
                page.wait_for_timeout(500); page.evaluate("for (const d of document.querySelectorAll('dialog[open]')) d.close()")
                if not narrow:   # a selection in the plain preview offers it as well
                    page.evaluate("async () => { await selectFile('app.py', null); }")
                    page.evaluate("b => { const t = document.querySelector(b + ' .preview-text'), r = document.createRange(); r.selectNodeContents(t); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }", box); page.wait_for_selector(box + ' .fn-bar'); look('selected')
                    arranged.append(f"{tag}: the bar for a selection says \"{page.inner_text(box + ' .fn-bar span')}\""); page.evaluate('getSelection().removeAllRanges()')
                page.evaluate("async () => { try { localStorage.setItem('aihub.md.view', 'rendered'); } catch (e) {} await selectFile('list.md', null); }"); page.wait_for_selector(box + ' .md-task input:not([disabled])'); look('boxes')
                size = page.evaluate("b => { const r = document.querySelector(b + ' .md-task input').getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }", box)
                rev = store.get_project(p, history=False)['revision']; press(box + ' .md-task input >> nth=0'); press(box + ' .md-task input >> nth=1'); page.wait_for_selector('.toast button:has-text("Undo")'); look('ticked')
                now = store.get_project(p); page.click('.toast button:has-text("Undo")'); page.wait_for_timeout(1200); back = store.read_file(p, 'list.md', include_base64=False)['text']
                arranged.append(f"{tag}: a box is {size}; two presses made {now['revision'] - rev} save, \"{now['history'][0]['metadata'].get('summary', '')}\"; after Undo the list is as before: {back.count('[ ]') == 2}")
            except Exception as e: arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


# 1.294.0: Canvas (static/js/canvas-*.js) in a real browser: a project's Tools, the preview, the editor by mouse, keys and touch, saving, the list, and Home's widget.
# Script errors and what PROBE finds stop the release; what the pass itself expected, and what it saw, are advisory lines.
CANVAS_SAW = """() => { const s = document.querySelector('#cv-dialog .cv') || document.querySelector('.cv'); if (!s) return 'no canvas'; const r = e => { if (!e || !e.getClientRects().length) return 'none'; const b = e.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round).join(' ') };
  const cards = [...s.querySelectorAll('.cv-card')], cut = cards.filter(c => { const i = c.querySelector('.cv-in'); return i && i.scrollHeight > i.clientHeight + 2 }).length, bars = [...s.querySelectorAll('.cv-ui')].filter(b => b.getClientRects().length);
  const out = bars.flatMap(b => [...b.querySelectorAll('button,a')]).filter(b => b.getClientRects().length && (b.getBoundingClientRect().left < s.getBoundingClientRect().left - 1 || b.getBoundingClientRect().right > s.getBoundingClientRect().right + 1)).map(b => b.textContent || b.getAttribute('aria-label'));
  return `stage ${r(s)}; ${s.querySelector('.cv-world').style.transform}; ${cards.length} cards, first ${r(cards[0])}, ${cut} cut off; ${s.querySelectorAll('.cv-arrow').length} arrows, one ${r(s.querySelector('.cv-line'))}; bars ${bars.map(r).join(' / ')}; frame ${r(s.querySelector('.cv-frame:not([hidden])'))}` + (out.length ? '; OUT OF THE STAGE: ' + out.join(', ') : ''); }"""


def canvas_pass(browser, url, out, problems):
    import store
    doc = {'nodes': [
        {'id': 'g', 'type': 'group', 'label': 'First steps', 'x': -30, 'y': -30, 'width': 660, 'height': 200},
        {'id': 'a', 'type': 'text', 'text': '# Draw it\nWith **care**, and\n- a list\n- of things', 'x': 0, 'y': 0, 'width': 260, 'height': 140, 'color': '4'},
        {'id': 'b', 'type': 'text', 'text': 'Build it', 'x': 340, 'y': 30, 'width': 260, 'height': 60, 'color': '6'},
        {'id': 'f', 'type': 'file', 'file': 'docs/note.md', 'x': 0, 'y': 260, 'width': 260, 'height': 180},
        {'id': 'l', 'type': 'link', 'url': 'https://example.org/a/long/address/that/goes/on', 'x': 340, 'y': 260, 'width': 260, 'height': 90}],
        'edges': [{'id': 'e', 'fromNode': 'a', 'fromSide': 'right', 'toNode': 'b', 'toSide': 'left', 'label': 'then'}]}
    project = store.create_project('Canvas check', 'A project with a canvas')['id']
    store.patch_files(project, 0, 'Files', [{'path': 'README.md', 'content': '# Canvas check\n\nWhat this project is for, in a sentence.\n'}, {'path': 'docs/note.md', 'content': '# A note\n\nSome words to see on its card.\n'}])
    doc['nodes'].append({'id': 't', 'type': 'link', 'url': url + '#board/task/' + store.board_task_add('Measure how long it takes', '', project)['id'], 'x': 700, 'y': 30, 'width': 260, 'height': 100})
    for n, (width, scheme) in enumerate(((1400, 'dark'), (980, 'light'), (390, 'dark'), (390, 'light'))):
        touch = width < 1000; tag = f'{width}px {scheme} canvas'; name = f'Plan {n}.canvas'
        saw = lambda what: arranged.append(f'{tag}: {what}')
        store.patch_files(project, store.get_project(project, history=False)['revision'], 'Canvas', [{'path': name, 'content': json.dumps(doc)}])
        ctx = browser.new_context(viewport={'width': width, 'height': 800}, color_scheme=scheme, has_touch=touch, is_mobile=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)

        def look(where):
            checked[0] += 1; page.wait_for_timeout(350); page.screenshot(path=str(out / f'{width}-{scheme}-canvas-{where}.png'))
            for p in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {p}')
            errors.clear(); saw(f'{where}: {page.evaluate(CANVAS_SAW)}')

        def nodes(): return page.evaluate("cvE.bd.doc.nodes.map(n => [n.id, n.x, n.y, n.width, n.height, n.text || ''])")
        def want(ok, what):
            if not ok: saw('NOT AS EXPECTED: ' + what)
        def middle(node): b = page.locator(f'#cv-dialog .cv-card[data-id="{node}"]').bounding_box(); return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2
        try:
            page.goto(url + '#project/' + project); page.wait_for_selector('#project-tools'); page.wait_for_load_state('networkidle')
            page.click('#project-tools'); page.locator('#project-tools-menu [role=menuitem]', has_text='Canvas').click(); page.wait_for_selector('#ptool-body .cv .cv-card'); look('tool')
            page.locator('#ptool-body button', has_text='As a list').click(); page.wait_for_selector('.cv-list'); look('list')
            page.locator('#ptool-body button.primary', has_text='Edit').click(); page.wait_for_selector('#cv-dialog[open] .cv-tools'); page.wait_for_selector('#cv-dialog .cv-card[data-id="t"] .pill'); look('editor')
            want('Measure how long it takes' in page.inner_text('#cv-dialog .cv-card[data-id="t"]'), 'the linked task shows its name')
            x, y = middle('b'); was = dict((i[0], i[1:]) for i in nodes())
            if touch:
                page.touchscreen.tap(x, y); page.wait_for_selector('.cv-strip:not([hidden])'); look('chosen')
                cdp = ctx.new_cdp_session(page); send = lambda kind, *at: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': a, 'y': b, 'id': i} for i, (a, b) in enumerate(at)]})
                send('touchStart', (x, y))
                for i in range(1, 9): send('touchMove', (x, y + 6 * i)); page.wait_for_timeout(20)
                send('touchEnd'); page.wait_for_timeout(100); now = dict((i[0], i[1:]) for i in nodes()); want(now['b'][1] > was['b'][1] + 20, f"a finger moved the chosen card ({was['b'][:2]} to {now['b'][:2]})")
                z = page.evaluate('cvE.bd.cam.z'); cx, cy = width / 2, 500; send('touchStart', (cx - 40, cy), (cx + 40, cy))
                for i in range(1, 9): send('touchMove', (cx - 40 - 5 * i, cy), (cx + 40 + 5 * i, cy)); page.wait_for_timeout(20)
                send('touchEnd'); page.wait_for_timeout(100); saw(f"two fingers: {z:.2f} to {page.evaluate('cvE.bd.cam.z'):.2f}"); want(page.evaluate('cvE.bd.cam.z') > z * 1.5, 'two fingers made it larger')
                page.click('.cv-tools [aria-label="Show all of it"]'); page.wait_for_timeout(100); x, y = middle('a'); page.touchscreen.tap(x, y); page.touchscreen.tap(x, y)
            else:
                page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + 30, y + 120, steps=8); page.wait_for_timeout(60); look('held'); page.mouse.up(); now = dict((i[0], i[1:]) for i in nodes())
                want(now['b'][1] > was['b'][1] + 60, f"the mouse moved the card ({was['b'][:2]} to {now['b'][:2]})")
                dot = page.locator('.cv-frame:not(.cv-frame-near) .cv-dot-right').bounding_box(); s = page.locator('#cv-dialog .cv').bounding_box(); page.mouse.move(dot['x'] + 7, dot['y'] + 7); page.mouse.down(); page.mouse.move(s['x'] + s['width'] - 160, s['y'] + s['height'] - 200, steps=8); page.mouse.up()
                page.wait_for_selector('.cv-write'); page.keyboard.type('Show it'); page.keyboard.press('Escape'); page.wait_for_timeout(80); want(page.evaluate("cvE.bd.doc.edges.length") == 2 and nodes()[-1][5] == 'Show it', 'pulled from its side to nowhere: a new card, joined')
                x, y = middle('a'); page.mouse.dblclick(x, y)
            page.wait_for_selector('textarea.cv-write'); want(page.evaluate("document.activeElement.className") == 'cv-write', 'the words have the keyboard'); look('writing')
            page.keyboard.press('Control+End'); page.keyboard.type('\nand three\nmore\nlines'); page.keyboard.press('Escape'); page.wait_for_timeout(150)
            now = dict((i[0], i[1:]) for i in nodes()); want('more' in now['a'][4] and now['a'][3] > 140, f"what was typed is on the card, and it grew ({now['a'][3]} high)"); look('written')
            page.keyboard.press('Tab'); page.keyboard.press('ArrowDown'); page.keyboard.press('Control+z'); saw('keys: on ' + str(page.evaluate("document.activeElement.dataset.id || document.activeElement.className")))
            page.click('.cv-strip .more-menu:first-of-type > button') if page.is_visible('.cv-strip .more-menu > button') else None; page.wait_for_timeout(100); look('colours'); page.keyboard.press('Escape')
            page.click('#cv-more'); page.wait_for_selector('#cv-more-menu:not([hidden])'); look('more'); page.locator('#cv-more-menu button', has_text='Tidy up').click(); look('tidy')
            page.click('.cv-head .primary'); until(page, "document.querySelector('.cv-state').textContent === 'Saved'"); saved = json.loads(store.read_file(project, name)['text']); want(any('more' in i.get('text', '') for i in saved['nodes']), 'it is in the saved file')
            saved['nodes'].append({'id': 'late', 'type': 'text', 'text': 'From an agent', 'x': 0, 'y': 700, 'width': 260, 'height': 60}); store.patch_files(project, store.get_project(project, history=False)['revision'], 'By an agent', [{'path': name, 'content': json.dumps(saved)}], device='Agent')
            page.evaluate('cvTakeIn(cvE)'); page.wait_for_selector('.cv-news:not([hidden])'); saw('news: ' + page.inner_text('.cv-news > :first-child')); look('news')
            page.click('.cv-head .ghost:not(.copy-btn)'); page.wait_for_selector('#cv-dialog[open]', state='detached')
            page.evaluate("([p, f]) => { cvHomeSet(p, f); view('home'); const n = cvHomePanel(); document.getElementById('home-view').prepend(n); }", [project, name]); page.wait_for_selector('.cv-home .cv-card'); look('home')
        except Exception as e:
            saw(f'stopped early ({type(e).__name__}: {why(e)})')
            try: page.screenshot(path=str(out / f'{width}-{scheme}-canvas-stopped.png'))
            except Exception: pass
            for e in errors: problems.append(f'{tag}: {e}')
        ctx.close()


def lead_pass(browser, url, out, problems, store):
    """1.320.0: Project lead (static/js/lead.js): the switch in the Tools pop-up, then the tab with a question, work and a long conversation, put in the database here."""
    p = store.create_project('Lead check', 'A shop for tea, for the layout check')['id']; now = time.time(); long = 'averyveryverylongunbrokenword' * 4
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width == 390
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} project lead'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))

            def look(where):
                checked[0] += 1; page.wait_for_timeout(250); page.screenshot(path=str(out / f'{width}-{scheme}-lead-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
            try:
                press = page.tap if touch else page.click
                with store.connect() as c:
                    for t in ('pl_leads', 'pl_says', 'pl_asks', 'pl_work', 'pl_notes'): c.execute(f'DELETE FROM {t} WHERE project=?', (p,))
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate('p => openProject(p)', p); page.wait_for_load_state('networkidle')
                if page.is_visible('#tab-lead'): problems.append(f'{tag}: the tab shows without a lead')
                press('#project-tools'); page.wait_for_selector('#project-tools-menu:not([hidden])'); press('#project-tools-menu .hc-menu-item:has-text("Project lead")'); page.wait_for_selector('#ptool-body .ld-form'); look('switch')
                with store.connect() as c:
                    c.execute("INSERT INTO pl_leads(project,is_on,state,settings,stand,made,updated) VALUES(?,1,'stopped',?,?,?,?)", (p, json.dumps({'first': {'computer': 'pc-x', 'agent': 'claude', 'model': '', 'label': 'Claude Code on laptop'}}), 'Goal: a shop.\n\n- Next: the bill', now, now))
                    for who, text in (('person', 'I want people to pay by invoice.'), ('lead', 'I start with the bill.\n\n1. The choice at checkout\n2. The mail ' + long), ('hub', 'Done: W1 (The choice at checkout)'), ('person', long)): c.execute('INSERT INTO pl_says(project,who,text,at) VALUES(?,?,?,?)', (p, who, text, now))
                    c.execute("INSERT INTO pl_asks(id,project,n,question,options,why,state,at) VALUES('pq_l',?,1,?,?,?,'open',?)", (p, 'Should the bill go out by mail or stand in the account?', json.dumps(['By mail', 'In the account', 'Both, and ' + 'a longer answer ' * 5]), 'It decides what is stored', now))
                    for n, state, title in ((1, 'dropped', 'The choice at checkout'), (2, 'asks', 'The mail with the bill ' + long)): c.execute("INSERT INTO pl_work(id,project,n,title,detail,why,state,at,updated) VALUES(?,?,?,?,'Do it well','You asked for it',?,?,?)", (f'pw_l{n}', p, n, title, state, now, now))
                    c.execute("INSERT INTO pl_notes(id,project,n,kind,text,quote,at) VALUES('pn_l',?,1,'person','Prices are in euros','always in euros',?)", (p, now))
                page.goto(url + '#project/' + p + '/lead'); page.reload(); page.wait_for_selector('#pane-lead .ld-ask'); look('tab')
                page.evaluate("for (const d of document.querySelectorAll('#pane-lead .ld-fold')) d.open = true"); page.wait_for_selector('#pane-lead .ld-form'); look('folds')
                seen = page.evaluate("""() => { const r = s => document.querySelector('#pane-lead ' + s).getBoundingClientRect(), b = document.getElementById('pane-lead'); return {beside: r('.ld-side').left >= r('.ld-chat').right, above: r('.ld-side').bottom <= r('.ld-chat').top + 1, waits: r('.ld-waits').bottom <= r('.ld-chat').top + 1, wide: b.scrollWidth - b.clientWidth, count: document.getElementById('count-lead').textContent} }""")
                if not (seen['beside'] if width > 1100 else seen['above']) or not seen['waits'] or seen['wide'] > 1 or seen['count'] != '2': problems.append(f'{tag}: not laid out as meant: {seen}')
            except Exception as e: problems.append(f'{tag}: {e}')
            finally: ctx.close()


def write_up_pass(browser, url, out, problems, store):
    """1.297.0: Write it up (static/js/write-up.js), from the Tools menu: the facts, no writer, and a draft that is put in the database here. As lines_pass."""
    p = store.create_project('Write it up check', 'A shop for tea, for the layout check')['id']
    put = lambda text, summary, **kw: store.patch_files(p, store.get_project(p, history=False)['revision'], summary, [{'path': 'README.md', 'content': text}], **kw)
    put('# Tea\n\nA small shop that sells tea.\n', 'A shop with a basket', model='sample-model')
    for i in range(16): put(f'# Tea\n\nA small shop that sells tea, take {i}.\n', f'Work number {i} on the basket and the bill ' + ('averyveryverylongunbrokenword' * 4 if i == 3 else ''))
    store.revision_name_set(p, 2, 'Shown to the first customer')
    now = time.time(); facts = [{'n': 1, 'id': 'name', 'group': 'about', 'text': 'The project is called Write it up check'}, {'n': 2, 'id': 'save:1', 'group': 'built', 'text': 'A save says: A shop with a basket', 'revision': 1}]
    with store.connect() as c: c.execute("INSERT INTO write_ups(id,project,owner,kind,ask,facts,text,marks,created,updated) VALUES(?,?,'','cv',?,?,?,?,?,?)", ('wu_layout', p, json.dumps({'for_whom': 'a small bank'}), json.dumps(facts),
        '## What it is\n- Built a shop with a basket [2].\n- Loved by everybody ' + 'averyveryverylongunbrokenword' * 3 + '.', json.dumps({'writer': 'Sample model on laptop'}), now, now))
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width == 390
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} write it up'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(250); page.screenshot(path=str(out / f'{width}-{scheme}-write-up-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
            try:
                press = page.tap if touch else page.click
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate('p => openProject(p)', p); page.wait_for_load_state('networkidle')
                page.wait_for_selector('#project-tools'); press('#project-tools'); page.wait_for_selector('#project-tools-menu:not([hidden])'); press('#project-tools-menu .hc-menu-item:has-text("Write it up")')
                page.wait_for_selector('#ptool-body .wu-facts', state='attached'); look('facts')
                page.evaluate("for (const d of document.querySelectorAll('#ptool-body .wu-group')) d.open = true"); look('facts-open')
                seen = page.evaluate("""() => { const b = document.getElementById('ptool-body'), r = n => n.getBoundingClientRect(), f = [...b.querySelectorAll('.wu-top .wu-field')].map(n => [Math.round(r(n).left - r(b).left), Math.round(r(n).top - r(b).top), Math.round(r(n).width)]);
                  return {body: Math.round(r(b).width), fields: f, facts: b.querySelectorAll('.wu-facts li').length, groups: b.querySelectorAll('.wu-group').length, filled: [...b.querySelectorAll('button.primary')].map(x => x.textContent), sideways: b.scrollWidth - b.clientWidth, tick: Math.round(r(b.querySelector('.wu-facts label')).height)}; }""")
                before = page.inner_text('#ptool-body p[role=status]'); press('#ptool-body .wu-facts input:not([disabled]) >> nth=0'); after = page.inner_text('#ptool-body p[role=status]')
                press('#ptool-body button:has-text("Open")'); page.wait_for_selector('#ptool-body .wu-text'); look('draft'); press('#ptool-body .askhub-ref >> nth=0'); page.wait_for_selector('#ptool-body .is-lit'); look('fact')
                lit = page.inner_text('#ptool-body .is-lit')[:60]; press('#ptool-body .wu-acts button:has-text("Edit")'); page.wait_for_selector('#ptool-body .wu-edit textarea'); look('edit'); wide = page.evaluate("Math.round(document.querySelector('.wu-edit textarea').getBoundingClientRect().width)")
                arranged.append(f'{tag}: {seen}; a tick: {before} then {after}; the pressed number shows: {lit}; the editor is {wide}px')
                if seen['sideways'] > 1 or len(seen['filled']) != 1 or before == after: arranged.append(f'{tag}: NOT AS EXPECTED, see the line above')
            except Exception as e: arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


def bring_work_pass(browser, url, out, problems, store):
    """1.331.0: Bring your work over (static/js/bring-work.js): where from, a pasted list with long words, what was made, and taken out again. As write_up_pass."""
    long = 'averyveryverylongunbrokenword' * 3
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width == 390
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} bring work'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(250); page.screenshot(path=str(out / f'{width}-{scheme}-bring-work-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
            try:
                press = page.tap if touch else page.click
                page.goto(url); page.wait_for_function("typeof bwOpen === 'function' && bwMay()"); page.evaluate('bwOpen()'); page.wait_for_selector('#bw-text'); look('from')
                words = 'Task\tNotes\tDone\nPaint ' + long + '\tWhite, twice. ' + long + '\t\nDig the hole\tBy the fence\t\nCall Ann\t\tyes\n'
                page.fill('#bw-text', words); press('#bw-body button:has-text("Look at what I pasted")'); page.wait_for_selector('#bw-go:not([disabled])'); look('pick')
                seen = page.evaluate("""() => { const b = document.getElementById('bw-body'); return {sideways: b.scrollWidth - b.clientWidth, rows: b.querySelectorAll('.bw-row').length, ticked: b.querySelectorAll('.bw-row input:checked').length, go: document.getElementById('bw-go').textContent} }""")
                press('#bw-go'); page.wait_for_selector('.bw-made'); look('made'); made = page.inner_text('.bw-made'); press('#bw-actions button:has-text("Undo all of it")'); page.wait_for_selector('#bw-text'); page.wait_for_function("document.getElementById('bw-said').textContent"); gone = page.inner_text('#bw-said')
                arranged.append(f'{tag}: {seen}; {made} {gone}')
                if seen['sideways'] > 1 or seen['rows'] != 3 or seen['ticked'] != 2 or seen['go'] != 'Make 2 paused tasks' or not gone.startswith('2 paused tasks taken out'): arranged.append(f'{tag}: NOT AS EXPECTED, see the line above')
            except Exception as e: arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


def first_plan_pass(browser, url, out, problems, store):
    """1.331.0: Say what you want to make (static/js/first-plan.js): its address, the questions, the plan with a long guess, and what is there afterwards. As write_up_pass."""
    long = 'averyveryverylongunbrokenword' * 3
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width == 390
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} first plan'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(250); page.screenshot(path=str(out / f'{width}-{scheme}-first-plan-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
            try:
                press = page.tap if touch else page.click
                with store.connect() as c: c.execute('DELETE FROM first_plans')
                page.goto(url + '#make'); page.wait_for_selector('#fp-what'); look('ask'); at = page.evaluate('location.hash')
                page.fill('#fp-what', 'A page with our recipes ' + long); press('#fp-dialog .fp-chip:has-text("Anyone")'); press('#fp-actions button.primary'); page.wait_for_selector('.fp-steps')
                with store.connect() as c:
                    r = c.execute('SELECT id,plan FROM first_plans').fetchone(); plan = json.loads(r['plan']); plan.update(guesses=['It needs no accounts, ' + long], later=['Pictures']); plan['steps'][1]['title'] += ' ' + long
                    c.execute('UPDATE first_plans SET plan=? WHERE id=?', (json.dumps(plan), r['id']))
                page.reload(); page.wait_for_selector('.fp-guess'); look('plan'); page.evaluate("document.querySelectorAll('.fp-step details').forEach(d => d.open = true)"); page.evaluate("document.getElementById('fp-body').scrollTop = 1e6"); look('plan-foot')
                seen = page.evaluate("""() => { const b = document.getElementById('fp-body'), d = document.getElementById('fp-dialog').getBoundingClientRect(); return {dialog: [Math.round(d.width), Math.round(d.height)], sideways: b.scrollWidth - b.clientWidth, steps: b.querySelectorAll('.fp-step').length,
                  filled: [...document.querySelectorAll('#fp-dialog button.primary')].map(x => x.textContent), buttons: [...document.querySelectorAll('#fp-actions button')].map(x => Math.round(x.getBoundingClientRect().height)), price: [...b.querySelectorAll('.fp-price .fp-chip')].map(x => Math.round(x.getBoundingClientRect().width))} }""")
                press('#fp-actions button:has-text("start later")'); page.wait_for_selector('.fp-done'); look('after'); said = page.inner_text('#fp-dialog .fp-said')
                press('#fp-actions button:has-text("Open the project")'); page.wait_for_function("document.body.dataset.view === 'detail'"); page.keyboard.press('Escape')
                arranged.append(f'{tag}: address {at}; {seen}; afterwards: {said}')
                if at != '#make' or seen['sideways'] > 1 or seen['filled'] != ['Make it and start'] or 'Nothing runs yet' not in said: arranged.append(f'{tag}: NOT AS EXPECTED, see the line above')
            except Exception as e: arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


def experiments_pass(browser, url, out, problems, store):
    """1.324.0: Experiments (static/js/experiments.js), from the Tools menu: the list, the form of each kind, and a finished experiment made in the database here. As write_up_pass."""
    import random
    p = store.create_project('Experiments check', 'For the layout check')['id']; store.patch_files(p, 0, 'A program', [{'path': 'train.py', 'content': 'print(1)\n'}])
    key = store.tokens_create('Lab box with a rather long name')['id']; r = random.Random(4)
    with store.connect() as c: c.execute('INSERT OR IGNORE INTO grants(project,device) VALUES(?,?)', (p, key))
    plan = {'question': 'Which model finds more of the harmful files, and does a higher rate help it?', 'expect': 'The big one', 'what': {'kind': 'command', 'check': 'train', 'host': key, 'image': 'python:3.12-slim'},
            'factors': [{'name': 'model', 'levels': ['small', 'medium', 'averyveryverylongunbrokenword' * 2]}, {'name': 'rate', 'levels': ['0.1', '0.5']}], 'repeats': 6, 'measures': [{'name': 'detection_rate'}, {'name': 'false_alarms'}], 'limits': {'usd': 5, 'hours': 24}}
    id = store.xp_start('', store.xp_save('', p, plan)); now = time.time()
    with store.connect() as c:
        for t in c.execute('SELECT id,combo FROM exp_trials WHERE experiment=?', (id,)).fetchall():
            bad = r.random() < .1
            c.execute('UPDATE exp_trials SET state=?,vals=?,seconds=?,cost=?,facts=?,output=?,why=?,started=?,finished=? WHERE id=?', ('failed' if bad else 'done', '{}' if bad else json.dumps({'detection_rate': round(.6 + t['combo'] * .05 + r.gauss(0, .03), 3), 'false_alarms': r.randint(0, 9)}),
                      2.0, .01, json.dumps({'revision': 1, 'computer': 'Lab box'}), 'epoch 1\n' + 'averyveryverylongunbrokenword' * 6, 'It ended with an error: boom' if bad else '', now, now, t['id']))
        c.execute("UPDATE experiments SET state='done',finished=? WHERE id=?", (now, id))
    store.xp_save('', p, dict(plan, question='A draft'))
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width == 390
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} experiments'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(250); page.screenshot(path=str(out / f'{width}-{scheme}-experiments-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
            try:
                press = page.tap if touch else page.click; B = '#ptool-body '
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate('p => openProject(p)', p); page.wait_for_load_state('networkidle')
                page.wait_for_selector('#project-tools'); press('#project-tools'); page.wait_for_selector('#project-tools-menu:not([hidden])'); press('#project-tools-menu .hc-menu-item:has-text("Experiments")')
                page.wait_for_selector('#xp-new'); look('list'); press('#xp-new'); page.wait_for_selector('#xp-question')
                sizes = {}
                for kind in ('question', 'command', 'task'):
                    page.select_option('#xp-kind', kind); page.wait_for_timeout(200); page.evaluate("for (const d of document.querySelectorAll('#ptool-body details')) d.open = true"); page.wait_for_timeout(700); look('form-' + kind)
                    sizes[kind] = page.evaluate("""() => { const b = document.getElementById('ptool-body'); return {sideways: b.scrollWidth - b.clientWidth, high: b.scrollHeight, filled: b.querySelectorAll('button.primary').length, narrow: Math.min(...[...b.querySelectorAll('input:not([type=checkbox]),select,textarea')].filter(n => n.getClientRects().length).map(n => Math.round(n.getBoundingClientRect().width)))}; }""")
                press(B + 'button:has-text("Back to the list")'); page.wait_for_selector('#xp-new'); press(B + '.token-row button >> nth=-1'); page.wait_for_selector(B + '.xp-strips', state='attached'); look('result')
                seen = page.evaluate("""() => { const b = document.getElementById('ptool-body'), r = n => n.getBoundingClientRect(), l = b.querySelector('.xp-line'), dots = [...b.querySelectorAll('.xp-dot')];
                  return {sideways: b.scrollWidth - b.clientWidth, strips: b.querySelectorAll('.xp-strip').length, dots: dots.length, outside: dots.filter(d => r(d).left < r(d.parentNode).left - 6 || r(d).right > r(d.parentNode).right + 6).length, line: Math.round(r(l).width), dot: getComputedStyle(dots[0]).backgroundColor, bar: Math.round(r(b.querySelector('.xp-ci')).width), scale: [...b.querySelectorAll('.xp-scale small')].map(n => n.textContent)}; }""")
                page.evaluate("for (const d of document.querySelectorAll('#ptool-body details')) d.open = true"); page.evaluate("document.querySelector('.xp-strips').scrollIntoView()"); look('strips'); press(B + '.token-row button >> nth=0'); page.wait_for_selector(B + '.xp-raw'); page.evaluate("document.querySelector('.xp-raw').scrollIntoView()"); look('raw')
                arranged.append(f'{tag}: forms {sizes}; the result {seen}')
                if seen['sideways'] > 1 or seen['outside'] or seen['strips'] != 7 or seen['bar'] < 2 or any(s['sideways'] > 1 or s['filled'] != 1 for s in sizes.values()): arranged.append(f'{tag}: NOT AS EXPECTED, see the line above')
            except Exception as e: arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


FILE_LINK_SAW = """() => { const d = document.querySelector('#file-dialog[open]') || document.querySelector('#cv-dialog[open]'); if (!d) return 'no pop-up';
  const r = d.getBoundingClientRect(), b = [...d.querySelectorAll(':scope > .actions > *, .cv-head .actions > *')].filter(n => n.getClientRects().length && n.textContent.trim()).map(n => { const q = n.getBoundingClientRect(); return n.textContent.trim() + ' ' + [q.left - r.left, q.top - r.top, q.width, q.height].map(Math.round).join('/'); });
  return Math.round(r.width) + 'x' + Math.round(r.height) + ' ' + b.join(', '); }"""


def file_link_pass(browser, url, out, problems, store):
    """1.298.0: a link to one file (static/js/file-link.js): open a file, copy its address, reload, go Back and Forward; a canvas by its address; a file that is gone. As lines_pass."""
    from urllib.parse import quote
    p = store.create_project('File link check', 'For the layout check')['id']; odd = 'docs/' + chr(0x8a08) + chr(0x753b) + ' 50% #1 (a?).md'
    store.patch_files(p, 0, 'Files', [{'path': odd, 'content': '# A plan\n\nSome words.\n'}, {'path': 'app.py', 'content': 'print(1)\n'},
        {'path': 'Plan.canvas', 'content': json.dumps({'nodes': [{'id': 'a', 'type': 'text', 'text': 'Draw it', 'x': 0, 'y': 0, 'width': 240, 'height': 80}], 'edges': []})}])
    want = '#file/' + p + '/' + quote(odd, safe='~')
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width == 390
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} file link'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(350); page.screenshot(path=str(out / f'{width}-{scheme}-file-link-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear(); arranged.append(f'{tag} {where}: {page.evaluate(FILE_LINK_SAW)}')

            def expect(ok, what):
                if not ok: arranged.append(f'{tag}: NOT AS EXPECTED: {what}; at {page.evaluate("location.hash")}')
            at = lambda: page.evaluate('location.hash')
            shown = "document.getElementById('file-dialog').open"
            try:
                press = page.tap if touch else page.click
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate("async p => { await openProject(p); showPane('files'); }", p); page.wait_for_load_state('networkidle')
                under = at(); page.evaluate("async f => { await selectFile(f, null); }", odd)
                if not page.evaluate(shown): press('#file-pane-expand')
                page.wait_for_selector('#file-dialog[open] #file-dialog-link'); page.wait_for_timeout(400); look('file'); expect(at() == want, f'the address of the file is {want}')
                page.evaluate("() => { Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async t => { window.linkCopied = t; }}}); }")
                press('#file-dialog-link'); page.wait_for_timeout(200); got = page.evaluate('window.linkCopied') or ''; expect(got.endswith(want), f'copied {got}')
                page.reload(); page.wait_for_selector('#file-dialog[open]'); page.wait_for_load_state('networkidle'); look('reload'); expect(at() == want and page.inner_text('#file-title') == odd, 'the same file after a reload')
                page.go_back(); until(page, '!' + shown); page.wait_for_timeout(300); expect(at() == under and page.is_visible('#pane-files'), f'Back closes it, on {under}')
                page.go_forward(); until(page, shown); expect(at() == want, 'Forward opens it again'); press('#close-file'); until(page, '!' + shown); page.wait_for_timeout(300); expect(at() == under, 'closing goes back')
                fresh = ctx.new_page(); fresh.set_default_timeout(10000); fresh.goto(got or url + want); fresh.wait_for_selector('#file-dialog[open]'); expect(fresh.inner_text('#file-title') == odd, 'the copied link opens it in another tab'); fresh.close()
                page.goto('about:blank'); page.goto(url + '#file/' + p + '/Plan.canvas'); page.wait_for_selector('#cv-dialog[open] .cv-card'); page.wait_for_load_state('networkidle'); look('canvas')
                press('.cv-head .primary'); page.wait_for_selector('#cv-more'); expect(at().endswith('/Plan.canvas'), 'the canvas keeps its address'); press('#cv-more'); page.wait_for_selector('#cv-more-menu:not([hidden])'); look('canvas-more'); page.keyboard.press('Escape')
                page.evaluate("cvChange(cvE, cvSet(cvE.bd.doc, new Map([['a', {x: 40}]])))"); page.evaluate("location.hash = '#board'"); page.wait_for_timeout(600); expect(page.evaluate("!!cvE && cvE.bd.doc.nodes[0].x === 40") and at().endswith('/Plan.canvas'), 'a canvas with changes stays')
                page.evaluate('cvStep(cvE, true)'); press('.cv-head .ghost:not(.copy-btn)'); page.wait_for_selector('#cv-dialog[open]', state='detached'); page.wait_for_timeout(300); expect(at() == '#project/' + p + '/files', 'closed, the project is there')
                page.evaluate("p => { location.hash = '#file/' + p + '/gone.md'; }", p); page.wait_for_timeout(900); arranged.append(f"{tag}: a file that is gone says \"{page.evaluate('(document.querySelector(' + repr('.toast') + ') || {}).textContent')}\" at {at()}"); look('gone')
            except Exception as e:
                arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
                try: page.screenshot(path=str(out / f'{width}-{scheme}-file-link-stopped.png'))
                except Exception: pass
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


FILES_SAW = """() => { const r = n => { if (!n || !n.getClientRects().length) return 'none'; const b = n.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round).join('/') }, q = s => [...document.querySelectorAll(s)].filter(n => n.getClientRects().length);
  const rows = q('#pane-files .fm-row'), list = rows[0] && rows[0].closest('.fx-list,.file-list'), menu = q('.fm-row .hc-menu,.fm-file .hc-menu')[0], d = q('dialog[open]').pop(), end = rows[0] && [...rows[0].children].pop(), box = menu && menu.getBoundingClientRect(), clip = box && menu.closest('.fx-list,.file-list'), c = clip && clip.getBoundingClientRect();
  return `${rows.length} rows, first ${r(rows[0])}, its More ${r(end)}, list ${r(list)}` + (menu ? `; menu ${r(menu)}${box.left < 0 || box.right > innerWidth || c && (box.top < c.top - 1 || box.bottom > c.bottom + 1) ? ' CUT OFF' : ''}` : '')
    + (q('#files-chosen').length ? `; bar ${r(q('#files-chosen')[0])}` : '') + (d ? `; pop-up ${d.id || d.className} ${r(d)}${d.scrollWidth > d.clientWidth + 1 ? ' SIDEWAYS' : ''}, buttons ${[...d.querySelectorAll('.actions button,.fm-walk button')].filter(n => n.getClientRects().length).map(n => n.textContent + ' ' + r(n)).join(', ')}` : ''); }"""


def files_pass(browser, url, out, problems, store):
    """1.299.0: rename, move, copy and remove files, Select, the folder and file you had open, the next file, a picture at its real size and a drop beside the list (static/js/file-manage.js). As lines_pass."""
    import base64, struct, zlib
    chunk = lambda kind, data: struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    png = chr(137).encode('latin-1') + b'PNG\r\n' + bytes([26]) + b'\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 2400, 1800, 8, 0, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b''.join(bytes([0]) + bytes([(y // 90 % 2) * 120 + 60]) * 2400 for y in range(1800)))) + chunk(b'IEND', b'')
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width != 1400; tag = f'{width}px {scheme} files'
            p = store.create_project('Files check ' + tag, 'For the layout check')['id']; enc = lambda b: base64.b64encode(b).decode()
            store.checkpoint(p, 0, 'Files', files={'README.md': enc(b'# Read me\n\nSee docs/notes.md first.\n'), 'docs/notes.md': enc(b'# Notes\n\nSome words.\n'), 'docs/a very long name for a file that says what is in it.txt': enc(b'x\n'),
                'docs/api/one.md': enc(b'one\n'), 'pictures/large.png': enc(png), 'pictures/more.txt': enc(b'more\n'), 'pictures/note.txt': enc(b'note\n'), 'app.py': enc(b'print(1)\n')})
            names = lambda: sorted(store.get_project(p, history=False)['manifest'])
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; done = []
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(350); page.screenshot(path=str(out / f'{width}-{scheme}-files-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear(); arranged.append(f'{tag} {where}: {page.evaluate(FILES_SAW)}')

            def expect(ok, what):
                done.append(what)
                if not ok: arranged.append(f'{tag}: NOT AS EXPECTED: {what}; files {names()}')
            clear = lambda: page.evaluate("document.querySelectorAll('.toast').forEach(n => n.remove())")   # a message may lie over what is pressed next
            press = lambda sel, **kw: (clear(), (page.tap if touch else page.click)(sel, **kw))
            undo = lambda: ((page.tap if touch else page.click)('.toast button:has-text("Undo")'), page.wait_for_timeout(1200))
            row = lambda path: f'#pane-files .fx-list .fm-row:has(> .fx-row[title="{path}"])'
            more = lambda path: press(row(path) + ' > :is(.fm-more, .more-menu) >> nth=0')
            item = lambda path, what: press(row(path) + f' .hc-menu button:text-is("{what}")')
            yes = lambda: (press('dialog.fm-dialog[open] .actions button >> nth=1'), page.wait_for_selector('dialog.fm-dialog', state='detached'), page.wait_for_load_state('networkidle'), page.wait_for_timeout(300))
            shown = "document.getElementById('file-dialog').open"
            try:
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate("async p => { await openProject(p); showPane('files'); }", p); page.wait_for_load_state('networkidle')
                page.wait_for_selector('#pane-files .fm-on .fm-more'); page.wait_for_timeout(300); look('list')
                more('app.py'); page.wait_for_selector(row('app.py') + ' .hc-menu:not([hidden])'); look('menu'); item('app.py', 'Rename'); page.wait_for_selector('dialog.fm-dialog[open]'); page.fill('dialog.fm-dialog input', 'main.py'); page.wait_for_timeout(500); look('rename')
                yes(); expect('main.py' in names() and 'app.py' not in names(), 'Rename from a row'); undo(); expect('app.py' in names(), 'Undo puts the name back')
                press(row('docs/') + ' > .fx-row'); page.wait_for_selector(row('docs/notes.md')); more('docs/notes.md'); item('docs/notes.md', 'Move to'); page.wait_for_selector('dialog.fm-dialog[open] .fm-folder'); page.wait_for_timeout(500); look('move')
                said = page.inner_text('dialog.fm-dialog .fm-facts'); expect('README.md' in page.text_content('dialog.fm-dialog .fm-facts'), f'the question names README.md, which mentions the file; it says "{said[:90]}"')
                press('dialog.fm-dialog .fm-folder:text-is("docs/api/")'); page.wait_for_timeout(100); yes(); expect('docs/api/notes.md' in names(), 'Move to a folder that was pressed'); expect(page.evaluate('fxp.state.dir') == 'docs/', 'the explorer stays in the folder')
                page.evaluate("fxp.go('docs/api/')"); press(row('docs/api/notes.md') + ' > .fx-row'); page.wait_for_timeout(500); big = page.evaluate(shown); expect(big == (width != 1400) or not big, 'the file opens beside the list where there is room')
                box = 'file-dialog' if big else 'file-pane'; press(f'#{box}-history'); page.wait_for_selector(f'#{box}-body .fm-from'); look('moved-from'); expect(page.inner_text(f'#{box}-body .fm-from') == 'docs/notes.md', 'History names the old path')
                press(f'#{box}-body .fm-from'); page.wait_for_timeout(500); expect('Moved to' in page.inner_text(f'#{box}-body'), 'and opens its history'); page.evaluate("for (const d of document.querySelectorAll('dialog[open]')) shut(d)"); page.wait_for_timeout(400)
                page.evaluate("async p => { view('home'); await openProject(p); showPane('files'); }", p); page.wait_for_load_state('networkidle'); page.reload(); page.wait_for_selector('#pane-files .fm-row'); page.wait_for_load_state('networkidle'); page.wait_for_timeout(300)
                expect(page.evaluate('fxp.state.dir') == 'docs/api/', 'the folder is open again after a reload'); expect(page.evaluate(shown) is False and (big or page.evaluate("paneFile && paneFile.path") == 'docs/api/notes.md'), 'and the file beside it, never as a pop-up')
                page.evaluate("fxp.go('')"); press('#files-select'); page.wait_for_selector('#files-chosen:not([hidden])'); press(row('app.py') + ' > .fx-row'); press(row('docs/') + ' .fm-tick'); look('select'); expect('4 files' in page.inner_text('#files-chosen'), 'a file and a folder of three are four files')
                with page.expect_download() as got: press('#files-chosen button:has-text("ZIP")')
                expect(got.value.suggested_filename.endswith('-4-files.zip'), 'the ZIP holds the four'); press('#files-chosen button:has-text("Move to")'); page.wait_for_selector('dialog.fm-dialog[open]'); page.fill('dialog.fm-dialog input', 'old'); page.wait_for_timeout(300); look('move-new-folder')
                yes(); expect('old/docs/api/one.md' in names() and 'old/app.py' in names(), 'both moved in one save'); more('old/'); page.wait_for_timeout(200); look('folder-menu'); item('old/', 'Remove'); page.wait_for_selector('dialog.fm-dialog[open]'); page.wait_for_timeout(500); look('remove')
                expect(page.evaluate("document.activeElement.textContent") == 'Cancel', 'Cancel has the focus before something is removed'); yes(); expect(not [n for n in names() if n.startswith('old/')], 'a folder removed'); undo(); expect('old/app.py' in names(), 'and brought back')
                page.evaluate("fxp.go('pictures/')"); press(row('pictures/large.png') + ' > .fx-row'); page.wait_for_timeout(500)
                if not page.evaluate(shown): press('#file-pane-expand')
                page.wait_for_selector('#file-dialog[open] .preview-img.fm-zoom'); page.wait_for_timeout(300); look('picture'); press('#file-dialog .preview-img'); page.wait_for_timeout(200); look('picture-real')
                expect(page.evaluate("document.querySelector('#file-dialog .preview-img').clientWidth") == 2400, 'a press shows the picture at its real size'); press('#file-dialog .preview-img', position={'x': 60, 'y': 60}); before = page.evaluate('history.length'); press('#file-dialog-walk button >> nth=1'); page.wait_for_timeout(400)
                expect(page.inner_text('#file-title') == 'pictures/more.txt' and page.inner_text('#file-dialog-walk span') == '2 of 3', 'Next goes to the next file of the folder'); page.focus('#file-dialog-walk button >> nth=0'); page.keyboard.press('ArrowRight'); page.wait_for_timeout(300)
                expect(page.inner_text('#file-title') == 'pictures/note.txt' and page.evaluate('location.hash').endswith('note.txt'), 'the arrow key too, and the address goes along'); expect(page.evaluate('history.length') == before, 'without an entry of its own'); look('last-file')
                press('#file-dialog-more'); page.wait_for_selector('#file-dialog-more-menu:not([hidden])'); page.wait_for_timeout(200); page.screenshot(path=str(out / f'{width}-{scheme}-files-dialog-menu.png')); arranged.append(f'{tag} dialog-menu: {page.evaluate(FILES_SAW)}')
                press('#file-dialog-more-menu button:text-is("Rename")'); page.wait_for_selector('dialog.fm-dialog[open]'); page.fill('dialog.fm-dialog input', 'last.txt'); page.wait_for_timeout(200); yes(); until(page, "document.getElementById('file-title').textContent === 'pictures/last.txt'"); expect(page.evaluate(shown), 'renamed from the pop-up, which shows it under its new name')
                press('#close-file'); page.wait_for_timeout(500); page.evaluate("showPane('overview')")
                drag = """kind => { const t = new DataTransfer(); t.items.add(new File(['x'], 'dropped.txt', {type: 'text/plain'})); const e = new DragEvent(kind, {bubbles: true, cancelable: true, dataTransfer: t}); document.getElementById('title').dispatchEvent(e); return e.defaultPrevented; }"""
                over = page.evaluate(drag, 'dragover'); look('drop-here'); took = page.evaluate(drag, 'drop'); page.wait_for_selector('.du-dialog[open]'); look('dropped'); expect(over and took and 'dropped.txt' in page.inner_text('.du-dialog'), 'a file dropped on Overview opens the upload list')
                page.keyboard.press('Escape'); page.wait_for_timeout(400); page.evaluate("view('home')"); expect(page.evaluate(drag, 'drop') and page.locator('.du-dialog[open]').count() == 0, 'on Home it is only said where files go')
                arranged.append(f"{tag}: looked at {len(done)} things: {'; '.join(done)}")
            except Exception as e:
                arranged.append(f'{tag}: this pass stopped early after "{done[-1] if done else "nothing"}" ({type(e).__name__}: {why(e)})')
                try: page.screenshot(path=str(out / f'{width}-{scheme}-files-stopped.png'))
                except Exception: pass
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


# 1.300.0: Find anything, replace everywhere (static/js/find-names.js, search-narrow.js, find-replace.js). As lines_pass: script errors and PROBE stop the release, the rest is advisory.
FIND_SAW = """s => { const n = document.querySelector(s); if (!n) return s + ' is not there'; const r = n.getBoundingClientRect(), kids = [...n.querySelectorAll('button, input, select, .cmdk-item')].filter(b => b.getClientRects().length);
  const out = kids.filter(b => { const q = b.getBoundingClientRect(); return q.left < r.left - 1 || q.right > r.right + 1; }).map(b => (b.textContent || b.id || b.className).slice(0, 30));
  return `${[r.left, r.top, r.width, r.height].map(Math.round).join('/')} sideways ${n.scrollWidth - n.clientWidth}; ` + kids.slice(0, 9).map(b => { const q = b.getBoundingClientRect(); return `${(b.textContent || b.id || b.type).trim().slice(0, 22)} ${Math.round(q.width)}x${Math.round(q.height)}`; }).join(', ') + (out.length ? '; STICKS OUT: ' + out.join(', ') : ''); }"""


def find_pass(browser, url, out, problems, store):
    """1.300.0: a file by its name in Jump to, Recently opened, the filters of the search with a reload, and In the files with Replace and Undo."""
    p = store.create_project('Find check', 'For the layout check')['id']; long = 'averyveryverylongunbrokenword' * 3
    store.patch_files(p, 0, 'Files', [{'path': 'src/server/settings.py', 'content': 'port = 8080\nhost = "0.0.0.0"\nprint(port, host)  # ' + long + ' port\n'},
        {'path': 'docs/' + long + '.md', 'content': '# Setup\n\nOpen port 8080 on the server, then port 8080 on the other one.\n'}, {'path': 'notes.md', 'content': 'Nothing here\n'}])
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width != 1400
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} find'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())

            def look(where, root=''):
                checked[0] += 1; page.wait_for_timeout(300); page.screenshot(path=str(out / f'{width}-{scheme}-find-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
                if root: arranged.append(f'{tag} {where}: {page.evaluate(FIND_SAW, root)}')

            def expect(ok, what): arranged.append(f"{tag}: {'seen' if ok else 'NOT AS EXPECTED'}: {what}")
            press = page.tap if touch else page.click
            text = lambda path: store.read_file(p, path, include_base64=False)['text']
            try:
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate('AIHubUI.openCommandPalette()'); page.wait_for_selector('#cmdk[open]'); page.keyboard.type('server sett')
                page.wait_for_selector('.cmdk-file'); look('jump', '#cmdk'); expect('settings.py' in page.inner_text('.cmdk-item >> nth=0'), 'the file is the first line: ' + page.inner_text('.cmdk-item >> nth=0').replace('\n', ' / '))
                page.keyboard.press('Enter'); page.wait_for_selector('#file-dialog[open] #file-dialog-body .preview-text'); expect(page.inner_text('#file-title').endswith('settings.py'), 'Enter opens it'); press('#close-file'); page.wait_for_selector('#file-dialog[open]', state='detached'); page.wait_for_timeout(400)
                page.evaluate('AIHubUI.openCommandPalette()'); page.wait_for_selector('#cmdk[open]'); page.wait_for_timeout(400); look('recent', '#cmdk'); expect(page.inner_text('.cmdk-group >> nth=0').lower() == 'recently opened' and 'settings.py' in page.inner_text('.cmdk-item >> nth=0'), 'Recently opened comes first, with the file'); page.keyboard.press('Escape'); page.wait_for_timeout(300)
                page.evaluate("view('projects')"); page.wait_for_load_state('networkidle'); page.wait_for_selector('#search'); page.fill('#search', 'port = 8080'); page.wait_for_selector('#fd-bar:not([hidden])'); page.wait_for_timeout(900)   # the search runs while you type, and what it shows moves what is below it
                page.evaluate("document.addEventListener('click', e => (window.fdHit = window.fdHit || []).push(e.target.id || e.target.className || e.target.tagName), true)"); press('#fd-more'); page.wait_for_timeout(300)
                expect(page.is_visible('#fd-exact'), f"More filters opens; the press reached {page.evaluate('window.fdHit || []')} on {page.evaluate('location.hash')}"); press('#fd-exact'); page.wait_for_timeout(900); look('search', '#fd-bar')
                got = page.inner_text('#search-results'); expect('settings.py' in got and 'line 1' in got, 'exact words find the line'); page.press('#search', 'Enter'); page.wait_for_timeout(600); at = page.evaluate('location.hash'); page.reload(); page.wait_for_load_state('networkidle'); page.wait_for_timeout(900)
                expect(page.input_value('#search') == 'port = 8080' and page.evaluate('location.hash') == at and 'settings.py' in page.inner_text('#search-results'), 'a reload keeps the search, ' + at)
                page.fill('#search', ''); page.focus('#search'); page.wait_for_selector('#fd-past:not([hidden])'); look('earlier', '#fd-past')
                page.evaluate("async p => { await openProject(p); showPane('files'); }", p); page.wait_for_load_state('networkidle'); page.wait_for_selector('#pane-files .fx-tools input')
                page.fill('#pane-files .fx-tools input', 'port'); page.wait_for_selector('.fd-offer:not([hidden])'); look('offer', '.fd-offer'); press('#fd-in-files'); page.wait_for_selector('.fd-line'); look('hits', '.fd-panel')
                expect(page.locator('.fd-line').count() == 3 and not page.is_visible('#pane-files .fx-list'), f"{page.locator('.fd-line').count()} lines, the names are away; {page.inner_text('.fd-said')}")
                press('.fd-line >> nth=0'); page.wait_for_selector('.fd-code .ww-on'); look('line'); narrow = page.evaluate("document.getElementById('file-dialog').open"); box = '#file-dialog-body' if narrow else '#file-pane-body'
                expect(page.locator(box + ' .ww-on').count() == 1, f"a press opens the line {'large' if narrow else 'beside the list'}: {page.inner_text(box + ' .ww-bar p')}")
                rows = page.evaluate("b => { const n = document.querySelector(b + ' .ww-on'), r = document.createRange(); r.selectNodeContents(n); const all = [...r.getClientRects()].filter(x => x.width > 1); return [new Set(all.map(x => Math.round(x.top / 6))).size, all.length, Math.round(n.getBoundingClientRect().height), n.textContent.trim()]; }", box)
                expect(rows[0] == 1 or narrow and len(rows[3]) > 30, f'the line is one line, its coloured words side by side (hub 1.307.0): {rows[1]} pieces on {rows[0]} rows, {rows[2]} px: {rows[3][:60]}')
                edit = '#file-dialog-edit' if narrow else '#file-pane-edit'; line = page.inner_text(box + ' .ww-bar p').split(' of ')[0]
                if page.evaluate("typeof ed2At === 'function'") and page.is_visible(edit):   # 1.304.0: Edit goes on at that line
                    press(edit); page.wait_for_selector('#file-editor[open] .ed-ta'); page.wait_for_timeout(500); at = page.text_content('#file-editor .ed-pos'); expect(at.startswith(line + ','), f'Edit opens at the line that was found, {line}: {at}')
                    press('#file-editor .ed-actions button:text-is("Close")'); page.wait_for_selector('#file-editor', state='detached'); page.wait_for_timeout(300)
                elif narrow: press('#close-file'); page.wait_for_selector('#file-dialog[open]', state='detached'); page.wait_for_timeout(300)
                press('#fd-replace'); page.fill('#fd-with', 'socket'); page.wait_for_timeout(300); look('replace', '.fd-panel'); press('.fd-ticks input >> nth=0'); page.wait_for_timeout(150); label = page.inner_text('#fd-go'); before = store.get_project(p, history=False)['revision']
                press('#fd-go'); page.wait_for_selector('.fd-done:not([hidden])'); page.wait_for_timeout(900); look('done', '.fd-panel'); after = store.get_project(p, history=False)['revision']; said = page.inner_text('.fd-done').replace('\n', ' ')
                expect(after == before + 1 and 'print(socket, host)' in text('src/server/settings.py') + text('docs/' + long + '.md') and 'port' in text('src/server/settings.py') + text('docs/' + long + '.md'), f'"{label}" made {after - before} save: {said}')
                press('.fd-done button'); page.wait_for_timeout(1500); expect('socket' not in text('src/server/settings.py') + text('docs/' + long + '.md'), 'Undo brings the text back'); look('undone', '.fd-panel')
                press('#fd-back'); page.wait_for_timeout(200); expect(page.is_visible('#pane-files .fx-list') and not page.is_visible('.fd-panel'), 'Back to names')
            except Exception as e:
                arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
                try: page.screenshot(path=str(out / f'{width}-{scheme}-find-stopped.png'))
                except Exception: pass
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


# 1.301.0: one after another (static/js/go-through.js): from Home through what waits, a change read and accepted in one window, a decision, the end, and a task over the page it was opened from.
WAITS_SAW = """() => { const d = [...document.querySelectorAll('dialog[open]')].pop(); if (!d) return 'no pop-up'; const r = n => { const b = n.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round).join(' '); };
  const bar = d.querySelector('.nx-bar'), foot = d.querySelector(':scope > .actions'), body = d.querySelector('.dialog-body'), at = document.activeElement;
  return `${d.id || d.className} ${r(d)} in ${innerWidth}x${innerHeight}; "${(d.querySelector('h2') || {}).textContent}"; body ${body ? r(body) : 'none'}; buttons ${foot ? [...foot.querySelectorAll('button')].filter(b => b.getClientRects().length && !b.closest('[hidden]')).map(b => b.textContent.trim() + (b.classList.contains('primary') ? '*' : '') + ' ' + r(b)).join(', ') : 'none'}; `
    + (bar ? `bar ${r(bar)} "${bar.querySelector('p').textContent}" | "${bar.querySelector('button').textContent}" ${r(bar.querySelector('button'))}` : 'no bar') + `; focus on ${at.tagName} "${at.textContent.slice(0, 40)}"; at ${location.hash}`; }"""


def waits_pass(browser, url, out, problems, store):
    p = store.create_project('Waits check', 'For the layout check')['id']; key = store.tokens_create('Waits check agent')['id']; other = store.tokens_create('Waits check computer')['id']
    store.patch_files(p, 0, 'Start', [{'path': 'app.py', 'content': 'x = 0\n'}, {'path': 'notes.md', 'content': '# Notes\n'}])
    rev = lambda: store.get_project(p, history=False)['revision']
    for n, (width, scheme) in enumerate([(w, s) for w in (390, 980, 1400) for s in ('dark', 'light')]):
        touch = width != 1400; tag = f'{width}px {scheme} one after another'; names = [f'Round {n} first, with a title long enough to take two lines on a phone', f'Round {n} second']; ids = []
        for name in names: ids.append(store.board_task_add(name, 'What to do', project_id=p, kind='task')['id'])
        hid = store.prompt_handoff_create(key, 'Change app.py', to=other)['id']
        store.patch_files(p, rev(), 'Changed app.py', [{'path': 'app.py', 'content': f'x = {n + 1}\n' + 'print(x)\n' * (n + 2)}], event_id='task-' + hid)
        with store.connect() as c:
            c.execute("UPDATE prompt_handoffs SET status='answered',reply='Changed app.py.' WHERE id=?", (hid,)); c.execute('INSERT INTO board_attempts(task,handoff,stage,at) VALUES(?,?,?,?)', (ids[0], hid, 'work', time.time()))
            for i in ids: c.execute("UPDATE board_tasks SET status='needs_you',result='It is done. Look at the change.',note='',updated=? WHERE id=?", (time.time(), i))
        change = store.propose_change(p, rev(), f'Round {n} change to the notes', [{'path': 'notes.md', 'content': f'# Notes {n}\n\nSome words.\n'}], auth=key)['id']
        ctx = browser.new_context(viewport={'width': width, 'height': 800}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; step = 'start'
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('dialog', lambda d: d.dismiss())

        def look(where):
            checked[0] += 1; page.wait_for_timeout(350); page.screenshot(path=str(out / f'{width}-{scheme}-waits-{where}.png'))
            for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
            errors.clear(); arranged.append(f'{tag} {where}: {page.evaluate(WAITS_SAW)}')

        def expect(ok, what): arranged.append(f'{tag}: ' + ('as expected: ' if ok else 'NOT AS EXPECTED: ') + what + ('' if ok else '; ' + page.evaluate(WAITS_SAW)))
        title = lambda: page.evaluate("(([...document.querySelectorAll('dialog[open]')].pop() || document).querySelector('h2') || {}).textContent || ''")
        press = page.tap if touch else page.click
        bar = 'dialog[open] .nx-bar button'
        try:
            step = 'Home'; page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate(MENU_OPEN); page.click('#home-tab', force=True)
            start = '[data-part="calm-attention"] .home-head button:has-text("Go through them")'; page.wait_for_selector(start); page.wait_for_timeout(400)
            arranged.append(f'{tag} Home: the button is ' + page.evaluate("s => { const h = document.querySelector('[data-part=\"calm-attention\"] .home-head'), b = h.querySelector('button'), r = b.getBoundingClientRect(), q = h.getBoundingClientRect(); return [r.width, r.height, q.width, q.height].map(Math.round).join(' ') + ', the first rows are ' + [...document.querySelectorAll('[data-part=\"calm-attention\"] .home-row strong')].slice(0, 6).map(x => x.textContent.slice(0, 30)).join(' | '); }", start))
            press(start); step = 'the first'; page.wait_for_selector(bar); page.wait_for_timeout(500); look('first'); expect(page.inner_text(bar) == 'Skip for now' and page.evaluate("document.activeElement.tagName") == 'H2', 'Skip for now, and the focus on the title')
            page.evaluate("([a, b, k]) => { for (const x of nx.items.keys()) if (!x.endsWith(a) && !x.endsWith(b) && !x.includes(k.split(':')[1])) nx.skipped.add(x); nx.opened = 0; }", [*ids, change])   # the rest of this hub's things stay out of the way
            step = 'on to ours'; first = title(); at = page.evaluate('nx.now')
            if not (at.endswith(ids[0]) or at.endswith(ids[1]) or change.split(':')[1] in at): press(bar); until(page, f'nx.now !== {json.dumps(at)} && !nx.busy')
            for turn in range(3):
                page.wait_for_timeout(550); now = page.evaluate('nx.now'); step = f'turn {turn}, {now}'
                if now.endswith(ids[0]):
                    look('task'); press('#board-task-dialog button:has-text("Read what it changed")'); page.wait_for_selector('#diff-dialog[open] .nx-answer.primary'); look('change')
                    expect(page.eval_on_selector_all('#diff-dialog .nx-answer', 'b => b.map(x => x.textContent).join()') == 'Send back,Mark done', 'the change has Send back and Mark done')
                    press('#diff-dialog .nx-answer.primary'); page.wait_for_selector('dialog.ask-dialog[open]'); look('asked'); press('dialog.ask-dialog[open] button.primary'); page.wait_for_selector('#diff-dialog:not([open])', state='attached')
                elif now.endswith(ids[1]): press('#board-reply-text'); page.fill('#board-reply-text', 'Make it shorter'); press('#board-task-dialog button:has-text("Send back with this")')
                else:
                    look('decision'); press('.decision-dialog[open] .actions button:has-text("Approve change")')
                until(page, "nx.settled && !nx.busy"); page.wait_for_timeout(700); look(f'settled-{turn}')
                expect(page.evaluate("document.activeElement.classList.contains('nx-go')"), 'the focus is on the way on'); expect(page.eval_on_selector_all('dialog[open] > .actions button.primary, dialog[open] > .nx-bar button.primary', "b => b.filter(x => x.getClientRects().length).length") == 1, 'one filled button')
                was = page.evaluate('nx.now'); still = title(); page.wait_for_timeout(500); expect(title() == still, 'nothing moves on by itself')
                if turn == 1 and not touch: page.keyboard.press('n')
                else: press(bar)
                until(page, f"!nx.busy && (!nx.on || nx.now !== {json.dumps(was)})")
            step = 'the end'; page.wait_for_selector('dialog.nx-box[open]'); look('end'); expect(page.locator('.nx-list li').count() == 3, 'three things are listed as settled'); press('dialog.nx-box[open] .actions button:has-text("Close")'); page.wait_for_selector('dialog.nx-box:not([open])', state='attached'); page.wait_for_timeout(500)
            expect(page.evaluate("currentView + location.hash") == 'home', 'Home is there again'); got = [store.board_task_get('web', i)['status'] for i in ids]; expect(got[0] == 'done' and got[1] != 'needs_you', f'the hub has them as {got}')
            step = 'over a project'; page.evaluate("async p => { await openProject(p); }", p); page.wait_for_load_state('networkidle'); page.evaluate('scrollTo(0, 200)'); page.wait_for_timeout(400); y = page.evaluate('scrollY'); under = page.evaluate('location.hash')
            page.evaluate("id => boardOpen(id)", ids[1]); page.wait_for_selector('#board-task-dialog[open]'); page.wait_for_timeout(400); look('over-project'); expect(page.evaluate("currentView + location.hash") == 'detail#board/task/' + ids[1], 'a task over the project, with its address')
            page.go_back(); until(page, "!document.getElementById('board-task-dialog').open"); page.wait_for_timeout(500); expect(page.evaluate("currentView + location.hash") == 'detail' + under and abs(page.evaluate('scrollY') - y) < 4, f'Back leaves the project as it was, at {y}')
            page.go_forward(); page.wait_for_selector('#board-task-dialog[open]'); page.reload(); page.wait_for_selector('#board-task-dialog[open]'); page.wait_for_timeout(600); expect(page.evaluate('currentView') == 'detail', 'after a reload it is over the project')
            if width == 1400:   # beside the Board: settled outside a round, the way on is offered when something else waits
                step = 'beside the Board'
                with store.connect() as c: c.execute("UPDATE board_tasks SET status='needs_you',note='' WHERE id=?", (ids[1],))
                page.goto('about:blank'); page.goto(url + '#board/task/' + ids[1]); page.wait_for_selector('#board-task-dialog.tp-docked[open]'); page.wait_for_timeout(600); expect(page.locator('.nx-bar').count() == 0, 'no bar while it is only open')
                press('#board-task-dialog > .actions button:has-text("Mark done")'); page.wait_for_selector('dialog.ask-dialog[open]'); press('dialog.ask-dialog[open] button.primary'); page.wait_for_selector('#board-task-dialog .nx-bar button'); look('beside')
        except Exception as e:
            arranged.append(f'{tag}: this pass stopped early at {step} ({type(e).__name__}: {why(e)})')
            try: arranged.append(f'{tag}: it showed {page.evaluate(WAITS_SAW)}'); page.screenshot(path=str(out / f'{width}-{scheme}-waits-stopped.png'))
            except Exception: pass
        finally:
            for x in errors: problems.append(f'{tag}: {x}')
            ctx.close()


READ_SAW = """b => { const box = document.querySelector(b); if (!box) return 'no box'; const q = box.getBoundingClientRect(), size = s => { const n = box.querySelector(s); if (!n || !n.getClientRects().length) return s + ' none'; const r = n.getBoundingClientRect(); return s + ' ' + [r.left - q.left, r.top - q.top, r.width, r.height].map(Math.round).join('/'); };
  const out = [...box.querySelectorAll('button,input,.rd-row,.rd-l,.rd-call,img')].filter(n => n.getClientRects().length && !n.closest('.rd-log,.rd-math,.md-table') && (n.getBoundingClientRect().right > q.right + 1 || n.getBoundingClientRect().left < q.left - 1)).map(n => n.className || n.tagName);
  return `box ${Math.round(q.width)}x${Math.round(q.height)}, sideways ${box.scrollWidth - box.clientWidth}; ` + ['.rd-toc', '.md-body', '.rd-call', '.rd-math math', 'mfrac', '.copy-btn', '.rd-top', '.rd-pick', '.rd-tree', '.rd-row', '.rd-mark', '.rd-folds', '.rd-turn', '.rd-log', '.rd-l', '.rd-level', '.rd-pair img', '.rd-slide input'].map(size).filter(x => !x.endsWith('none')).join(', ') + (out.length ? '; OUTSIDE: ' + [...new Set(out)].slice(0, 6).join(', ') : ''); }"""


BESIDE_SAW = r"""() => { const p = document.getElementById('beside'), shown = p && !p.hidden, r = n => { if (!n || !n.getClientRects().length) return 'none'; const b = n.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round).join('/'); };
  const edge = shown ? p.getBoundingClientRect().left : innerWidth, name = e => (e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + String(e.className).split(' ').join('.')) + ' "' + (e.textContent || '').trim().slice(0, 24) + '"', seen = e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden';
  const over = d => { for (let n = d.parentElement; n && n !== document.body; n = n.parentElement) if (/auto|scroll|hidden/.test(getComputedStyle(n).overflowX)) return true; return false; };
  const main = document.getElementById('main'), left = [...document.querySelectorAll('main button, main a.button, main input:not([type=file]), main select, main textarea, main h2, main h3, dialog.bs-left[open] button, dialog.bs-left[open] textarea')].filter(e => seen(e) && !over(e) && e.getBoundingClientRect().right > edge + 1);
  const box = document.querySelector('#board-task-dialog.tp-docked[open]') || p, inside = shown ? [...box.querySelectorAll('button, input, select, textarea, h2')].filter(e => seen(e) && !over(e) && (e.getBoundingClientRect().right > innerWidth + 1 || e.getBoundingClientRect().left < edge - 1)) : [];
  const d = document.querySelector('dialog.bs-left[open]'), side = document.getElementById('sidebar').getBoundingClientRect();
  return `pane ${shown ? r(p) : 'away'}, menu ${Math.round(side.width)}, main ${r(main)}` + (d ? `, at the left ${d.id} ${r(d)}` : '') + (box !== p ? `, task ${r(box)}` : '') + `, page ${document.documentElement.scrollWidth}/${innerWidth}`
    + (left.length ? `; UNDER THE PANE: ${left.slice(0, 6).map(e => name(e) + ' to ' + Math.round(e.getBoundingClientRect().right)).join(', ')}` : '') + (inside.length ? `; OUT OF THE PANE: ${inside.slice(0, 6).map(name).join(', ')}` : ''); }"""


def beside_pass(browser, url, out, problems, store):
    """Two things side by side (static/js/beside.js): a file, a task and a conversation held at the right while every page is opened at the left. Script errors stop the release;
    how it is laid out and what is expected is told in advisory lines, each by its name."""
    p = store.create_project('Side by side check', 'For the layout check')['id']
    store.patch_files(p, 0, 'Files', [{'path': 'docs/plan.md', 'content': '# The plan\n\n[The code](../src/app.py)\n\n' + '\n\n'.join(f'## Step {i}\n\n' + 'Some words that fill a line. ' * 9 for i in range(1, 25)) + '\n\n| a | b | c |\n|---|---|---|\n| 1 | 2 | 3 |\n'}, {'path': 'src/app.py', 'content': ''.join(f'def step_{i}():\n    return {i}  # {"a long comment " * 8}\n\n' for i in range(60))}])
    for width, scheme in ((1200, 'dark'), (1400, 'light'), (1920, 'dark')):
        ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} beside'
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('dialog', lambda d: d.dismiss())

        def look(where):
            checked[0] += 1; page.wait_for_timeout(300); page.screenshot(path=str(out / f'{width}-{scheme}-beside-{where}.png'))
            for x in errors: problems.append(f'{tag} {where}: {x}')
            errors.clear(); arranged.append(f'{tag} {where}: {page.evaluate(BESIDE_SAW)}')
            for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]): arranged.append(f'{tag} {where}: {x}')

        def expect(what, ok): arranged.append(f"{tag}: {'seen to work' if ok else 'NOT AS EXPECTED'}: {what}")
        at = lambda: page.evaluate('location.hash')
        show = lambda path: (page.evaluate("async f => { const p = await fxLoadProject(f[0]); await openFileDialog({project_id: f[0], revision: p.revision, path: f[1], hash: p.manifest[f[1]], size: p.sizes[f[1]], parts: false}); }", [p, path]), page.wait_for_load_state('networkidle'))
        opened = lambda d: page.evaluate("i => { const d = document.getElementById(i); return !!d && d.open; }", d)
        left = lambda d: page.evaluate("i => { const d = document.getElementById(i); return !!d && d.open && d.classList.contains('bs-left') && !d.matches(':modal'); }", d)
        try:
            page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate(MENU_OPEN); page.evaluate("p => openProject(p)", p); page.wait_for_load_state('networkidle')
            show('docs/plan.md'); look('before'); page.click('#file-dialog .bs-put'); page.wait_for_selector('#beside:not([hidden]) .md-body'); page.wait_for_load_state('networkidle'); look('file')
            expect('the focus is on the name of what is beside', page.evaluate("document.activeElement.id") == 'beside-name'); expect(f"the address is the page's own ({at()})", at().startswith('#project/'))
            page.evaluate("showPane('files')"); page.wait_for_timeout(300); look('files')
            page.click('#beside .md-body .md-link'); until(page, "document.getElementById('file-dialog').open"); page.wait_for_load_state('networkidle'); expect('a link in the plan opens its file at the left', left('file-dialog') and page.inner_text('#file-title') == 'src/app.py'); look('two-files')
            page.mouse.move(width - 100, 500); page.mouse.wheel(0, 600); page.wait_for_timeout(300); expect('the pane scrolls while a file is open at the left', page.evaluate("document.getElementById('beside-body').scrollTop") > 100)
            if page.is_visible('#file-dialog-edit'):
                page.click('#file-dialog-edit'); page.wait_for_selector('#file-editor[open] textarea'); expect('the editor opens at the left', left('file-editor')); page.keyboard.type('# typed here'); look('editor')
                page.click('#beside .bs-x'); page.wait_for_timeout(300); expect('closing the pane keeps the editor and its text', page.evaluate("(() => { const d = document.getElementById('file-editor'); return d.open && d.matches(':modal') && d.querySelector('textarea').value.includes('typed here'); })()")); look('editor-alone')
                page.evaluate("edClose(true)"); page.wait_for_timeout(500); show('docs/plan.md'); page.click('#file-dialog .bs-put'); page.wait_for_selector('#beside:not([hidden]) .md-body')
            else: arranged.append(f'{tag}: no Edit here'); page.keyboard.press('Escape'); page.wait_for_timeout(300)
            box = page.locator('#beside-bar').bounding_box(); before = page.evaluate('bsPx'); page.mouse.move(box['x'] + 5, 450); page.mouse.down(); page.mouse.move(box['x'] - 60, 450, steps=4); page.mouse.up(); page.wait_for_timeout(300); after = page.evaluate('bsPx'); expect(f'the line can be dragged ({before} to {after})', after > before or width == 1200)
            page.focus('#beside-bar'); page.keyboard.press('End'); expect('and moved with the keyboard', page.evaluate('bsPx') == 380); page.dblclick('#beside-bar'); page.wait_for_timeout(200)
            for v in ('home',) + VIEWS: page.evaluate("v => document.getElementById(v + '-tab').click()", v); page.wait_for_load_state('networkidle'); look('with-' + v)
            page.evaluate("openHubSettings()"); page.wait_for_load_state('networkidle'); look('with-settings')
            tid = page.evaluate("async p => { const r = await api('board_task_add', {title: 'Read the plan and do step 1', detail: 'As it says.', project_id: p}); return r.id; }", p); page.evaluate("view('home')"); page.wait_for_load_state('networkidle')
            page.evaluate("t => boardOpen(t)", tid); page.wait_for_selector('#board-task-dialog[open]'); page.wait_for_timeout(300); expect('a task opens at the left beside its file', left('board-task-dialog')); look('task-and-file')
            if page.locator('#board-reply-text').count(): page.fill('#board-reply-text', 'half a reply')
            page.click('#beside >> text=Swap'); page.wait_for_selector('#board-task-dialog.tp-docked[open]'); page.wait_for_load_state('networkidle'); page.wait_for_timeout(300); expect('swapped: the task is beside, the file at the left', left('file-dialog') and page.evaluate("bs.kind") == 'task'); look('swapped')
            if page.locator('#board-reply-text').count(): expect('the reply being written came along', page.input_value('#board-reply-text') == 'half a reply'); page.fill('#board-reply-text', '')
            page.evaluate("document.getElementById('projects-tab').click()"); page.wait_for_load_state('networkidle'); expect('the menu works, and the task stays', page.evaluate("currentView") == 'projects' and opened('board-task-dialog') and not opened('file-dialog')); look('task')
            page.evaluate("async () => { if (!(await api('talks_list')).rows.length) await api('talk_send', {message: 'What is in the plan?'}); }"); page.evaluate("location.hash = '#talk'"); page.wait_for_selector('.talk-item'); page.locator('.talk-item').first.click(); page.wait_for_selector('.talk-turn'); page.fill('.talk-box textarea', 'not sent yet')
            page.click('.talk-head .bs-put'); page.wait_for_selector('#beside-body .talk-turn'); page.wait_for_load_state('networkidle'); expect('the conversation moved with what was typed', page.input_value('#beside-body .talk-box textarea') == 'not sent yet' and not opened('board-task-dialog')); look('talk')
            box = page.locator('#beside-body .talk-box').bounding_box(); expect(f'the box to write in is in view {box}', bool(box) and box['y'] + box['height'] <= 901 and box['y'] > 0)
            show('src/app.py'); expect('a chat next to its file', left('file-dialog')); look('talk-and-file'); page.focus('#file-dialog-body') if page.locator('#file-dialog-body[tabindex]').count() else page.focus('#close-file'); page.keyboard.press('Escape'); page.wait_for_timeout(400); expect('Escape closes the file, not the conversation', not opened('file-dialog') and page.evaluate("!!bs"))
            page.reload(); page.wait_for_load_state('networkidle'); page.wait_for_selector('#beside-body .talk-turn'); expect('it is there after a reload, words and all', page.input_value('#beside-body .talk-box textarea') == 'not sent yet'); look('reload')
            page.set_viewport_size({'width': 1000, 'height': 900}); page.wait_for_timeout(500); expect('a narrow window puts the pane away', not page.is_visible('#beside')); look('narrow'); page.set_viewport_size({'width': width, 'height': 900}); page.wait_for_selector('#beside-body .talk-turn'); expect('and room brings it back', True)
            page.set_viewport_size({'width': 390, 'height': 800}); page.wait_for_timeout(400); expect('on a phone there is no pane', not page.is_visible('#beside')); show('docs/plan.md'); expect('and no button for it', not page.locator('.bs-put >> visible=true').count()); look('phone-file'); page.keyboard.press('Escape'); page.wait_for_timeout(300)
            page.set_viewport_size({'width': width, 'height': 900}); page.wait_for_selector('#beside-body .talk-turn'); page.fill('#beside-body .talk-box textarea', ''); page.click('#beside .bs-x'); page.wait_for_timeout(300); expect('closed, the page is as it was', page.evaluate("document.getElementById('main').getBoundingClientRect().right") >= min(width, 1720) - 20 and not page.evaluate("bsShifted.length")); look('closed')
        except Exception as e:
            arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            try: page.screenshot(path=str(out / f'{width}-{scheme}-beside-stopped.png'))
            except Exception: pass
        finally:
            for x in errors: problems.append(f'{tag}: {x}')
            ctx.close()


def read_pass(browser, url, out, problems, store):
    """1.302.0: Easier to read (static/js/read-view.js, math-lite.js, file-tree-view.js, long-text.js, print-one.js, picture-pair.js). As lines_pass: script errors and PROBE stop the release,
    the rest is told in advisory lines, each expectation by its name."""
    import base64
    enc = lambda x: base64.b64encode(x if isinstance(x, bytes) else x.encode()).decode()
    pic = lambda colour, w=320: f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="160"><rect width="{w}" height="160" fill="{colour}"/><circle cx="160" cy="80" r="60" fill="white"/></svg>'
    fence = chr(96) * 3
    doc = '# A long plan\n\nWords with a note[^1], a price of $5 and $6, and $E = mc^2$ in a line.\n\n> [!WARNING]\n> Read this *first*.\n\n' + ''.join(f'## Part {i}\n\n' + 'Some words that fill a line or two of the page. ' * 12 + '\n\n### Detail {0}\n\nMore.\n\n'.format(i) for i in range(1, 9)) \
        + '$$\n\\frac{-b \\pm \\sqrt{b^2-4ac}}{2a} = \\sum_{i=1}^{n} \\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}\n$$\n\n' + fence + 'py\nprint("a line of code")\n' + fence + '\n\n![A picture](pic.svg)\n\n[A site](https://example.com/a)\n\n[^1]: The note itself.\n'
    data = json.dumps({'name': 'run', 'big': 12345678901234567890, 'scenarios': [{'name': f's{i}', 'state': 'fail' if i == 180 else 'ok', 'words': 'long ' * 60 if i == 0 else 'x'} for i in range(214)]})
    log = ''.join(f'2025-01-01 10:00:00 {"ERROR" if i % 400 == 0 else "INFO"} line {i} ' + 'word ' * 18 + '\n' for i in range(1, 24001))
    p = store.create_project('Easier to read check', 'For the layout check')['id']; task = store.board_task_add('A task to look at in the Work Log', '', p, kind='task')['id']; store.board_task_set(task, status='cancelled')
    store.checkpoint(p, 0, 'One', files={'plan.md': enc(doc), 'run.json': enc(data), 'set.yaml': enc('a:\n  b: 1\n  c:\n  - x\n  - y\nd:\n  e: 2\n'), 'app.log': enc(''.join(log.splitlines(True)[:1500])), 'long.log': enc(log), 'pic.svg': enc(pic('teal'))})
    store.checkpoint(p, 1, 'Two', files={'pic.svg': enc(pic('purple'))}); size = len(log.encode())
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width != 1400
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} read'; box = '#file-dialog-body'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('dialog', lambda d: d.dismiss())
            press = page.tap if touch else page.click

            def look(where, at=None):
                checked[0] += 1; page.wait_for_timeout(300); page.screenshot(path=str(out / f'{width}-{scheme}-read-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear(); arranged.append(f'{tag} {where}: {page.evaluate(READ_SAW, at or box)}')

            def expect(what, ok): arranged.append(f"{tag}: {'seen to work' if ok else 'NOT AS EXPECTED'}: {what}")

            def show(path): page.evaluate("async f => { const p = await fxLoadProject(f[0]); await openFileDialog({project_id: f[0], revision: p.revision, path: f[1], hash: p.manifest[f[1]], size: p.sizes[f[1]], parts: false}); }", [p, path]); page.wait_for_load_state('networkidle')
            text = lambda sel: page.inner_text(box + ' ' + sel)
            count = lambda sel: page.locator(box + ' ' + sel).count()
            try:
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate("p => { try { localStorage.setItem('aihub.md.view', 'rendered'); } catch (e) {} return openProject(p); }", p); page.wait_for_load_state('networkidle')
                page.evaluate("() => { Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {writeText: async t => { window.readCopied = t; }}}); }")
                show('plan.md'); page.wait_for_selector(box + ' .rd-toc'); look('markdown')
                expect('formulas are drawn, prices are not', count('math') == 2 and '$5 and $6' in text('.md-body'))
                if not page.evaluate("b => document.querySelector(b + ' .rd-toc').open", box): press(box + ' .rd-toc > summary'); page.wait_for_timeout(200); look('contents')
                pressed = text('.rd-toc .link-button >> nth=10'); was = page.evaluate('scrollY'); press(box + ' .rd-toc .link-button >> nth=10'); page.wait_for_timeout(700)
                if width == 1400: expect('Contents marks the part that was pressed, and the page behind stays', page.evaluate("b => (document.querySelector(b + ' .rd-toc [aria-current]') || {}).textContent", box) == pressed and page.evaluate('scrollY') == was)   # 1.312.6
                expect('a press in Contents goes to its heading', page.evaluate("b => { const h = document.activeElement, q = document.querySelector(b).getBoundingClientRect(), r = h.getBoundingClientRect(); return h.classList.contains('md-h') && r.top >= q.top - 2 && r.top < q.bottom; }", box))
                look('jumped'); arranged.append(f"{tag}: Contents marks {page.evaluate('b => (document.querySelector(b + ' + repr(' .rd-toc [aria-current]') + ') || {}).textContent', box)}")
                page.evaluate("b => document.querySelector(b + ' .md-h .rd-anchor').click()", box); page.wait_for_timeout(200); link = page.evaluate('window.readCopied') or ''; expect(f'a heading has a link ({link[-40:]})', '/~' in link)
                page.evaluate("b => document.querySelector(b + ' .rd-ref button').scrollIntoView({block: 'center'})", box); press(box + ' .rd-ref button'); page.wait_for_timeout(700); expect('a footnote goes to its note', page.evaluate("!!document.activeElement.closest('.rd-notes li')")); look('note')
                fresh = ctx.new_page(); fresh.set_default_timeout(10000); fresh.goto(url + '#file/' + p + '/plan.md/~part-7'); fresh.wait_for_selector('#file-dialog[open] .rd-toc'); fresh.wait_for_timeout(1200)
                where = fresh.evaluate("() => { const h = document.querySelector('#file-dialog-body [data-anchor=part-7]').getBoundingClientRect(), q = document.querySelector('#file-dialog-body').getBoundingClientRect(); return [Math.round(h.top - q.top), Math.round(q.height), location.hash]; }"); expect(f'a link to a heading opens the file there {where}', -5 <= where[0] < where[1]); fresh.close()
                page.evaluate("() => { window.print = () => { window.readPrint = document.querySelectorAll('#rd-print').length; }; }"); press('#file-dialog > .actions .more-menu:has(button:has-text("Print")) > button'); page.wait_for_selector('#file-dialog .hc-menu:not([hidden])'); look('more', '#file-dialog'); press('#file-dialog .hc-menu:not([hidden]) button:has-text("Print")')
                until(page, 'window.readPrint === 1'); page.emulate_media(media='print'); page.wait_for_timeout(400); page.screenshot(path=str(out / f'{width}-{scheme}-read-print.png'))
                sheet = page.evaluate("() => { const s = document.getElementById('rd-print'), r = s.getBoundingClientRect(), i = s.querySelector('img'), seen = [...document.body.children].filter(n => n !== s && n.getClientRects().length).map(n => n.id || n.tagName); return {at: [r.left, r.top, r.width, r.height].map(Math.round), seen, dialog: document.getElementById('file-dialog').getClientRects().length, colour: getComputedStyle(s).color, words: getComputedStyle(s.querySelector('p')).color, picture: i ? [i.naturalWidth, Math.round(i.getBoundingClientRect().width)] : null, links: s.textContent.includes('(https://example.com/a)')}; }")
                arranged.append(f'{tag}: the print sheet {sheet}'); expect('the sheet prints alone, with its picture and its link written out', not sheet['seen'] and not sheet['dialog'] and bool(sheet['picture']) and sheet['links'])
                if width == 1400:
                    try: arranged.append(f"{tag}: as a PDF it has {len(page.pdf(prefer_css_page_size=True))} bytes")
                    except Exception as e: arranged.append(f'{tag}: no PDF was made here ({str(e)[:80]})')
                page.emulate_media(media='screen'); page.evaluate("() => { dispatchEvent(new Event('afterprint')); }"); page.wait_for_timeout(300); expect('the sheet goes away after printing', page.evaluate("!document.getElementById('rd-print') && !document.body.classList.contains('rd-printing')"))
                show('run.json'); page.wait_for_selector(box + ' .rd-tree'); look('json'); expect('a long number stays exact', '12345678901234567890' in text('.rd-tree'))
                press(box + ' .rd-row:has-text("scenarios")'); page.wait_for_timeout(200); expect(f"a press opens a part ({count('.rd-row')} rows)", count('.rd-row') > 200)
                page.fill(box + ' .rd-top input', 'fail'); page.wait_for_selector(box + ' .rd-hit'); press(box + ' .rd-hit >> nth=0'); page.wait_for_timeout(200); expect(f"a find goes to its place ({text('.rd-path')})", text('.rd-path') == 'scenarios[180].state')
                look('json-found'); press(box + ' .rd-acts button >> nth=0'); page.wait_for_timeout(150); expect('Copy path', page.evaluate('window.readCopied') == 'scenarios[180].state'); page.focus(box + ' .rd-row[tabindex="0"]'); page.keyboard.press('ArrowLeft'); page.keyboard.press('ArrowLeft'); expect('the arrow keys close a part', text('.rd-path') == 'scenarios[180]')
                show('set.yaml'); page.wait_for_selector(box + ' .rd-turn'); look('yaml'); high = page.evaluate("b => document.querySelector(b + ' .rd-folds').offsetHeight", box); press(box + ' .rd-turn >> nth=0'); page.wait_for_timeout(150); expect('a part of YAML closes', page.evaluate("b => document.querySelector(b + ' .rd-folds').offsetHeight", box) < high)
                show('app.log'); page.wait_for_selector(box + ' .rd-l'); look('log'); press(box + ' .rd-top button:has-text("Errors and warnings")'); page.wait_for_timeout(400); expect(f"only errors: {text('.rd-said')}", count('.rd-l') == 3); look('log-errors')
                show('long.log'); page.wait_for_selector(box + ' .rd-l'); expect(f"a log of {size} bytes opens in parts: {text('.rd-said')}", size > 2097152 and '24,000' in text('.rd-said')); press(box + ' .rd-top button:has-text("End")'); page.wait_for_timeout(800); expect('End shows the last line', 'line 24000 ' in text('.rd-l >> nth=-1')); look('long-end')
                page.fill(box + ' .rd-top input', 'line 23999 '); page.keyboard.press('Enter'); page.wait_for_timeout(1500); expect(f"only lines with: {text('.rd-said')}", count('.rd-l') == 1); press(box + ' button.rd-num'); page.wait_for_selector(box + ' .rd-here'); look('long-place')
                page.wait_for_timeout(300); press('#close-file'); page.wait_for_timeout(500)
                page.evaluate("async p => { openDialog(document.getElementById('diff-dialog')); await gvDialog({project_id: p, a: 1, b: 2}); }", p); page.wait_for_selector('#diff-guided .rd-pair button:has-text("Slide")'); page.wait_for_timeout(300); look('pictures', '#diff-guided')
                press('#diff-guided .rd-pair button:has-text("Slide")'); page.wait_for_timeout(200); page.focus('#diff-guided .rd-slide input'); page.keyboard.press('ArrowLeft'); look('pictures-slide', '#diff-guided')
                edge = page.evaluate("() => { const [a, b] = document.querySelectorAll('#diff-guided .rd-pair img'), i = document.querySelector('#diff-guided .rd-slide input'); const r = n => { const q = n.getBoundingClientRect(); return [q.left, q.top, q.width].map(Math.round); }; return [r(a), r(b), r(i), b.style.clipPath, i.value]; }"); expect(f'the two pictures lie on each other and the slider moves the edge {edge}', edge[0] == edge[1] and edge[4] == '49')
                page.evaluate("() => { try { localStorage.removeItem('aihub.pictures.view'); } catch (e) {} }")
                page.evaluate("id => { for (const d of document.querySelectorAll('dialog[open]')) shut(d); setTimeout(() => run(() => workLogTask(id))(), 400); }", task); page.wait_for_selector('#worklog-dialog[open]'); page.wait_for_timeout(300)   # 1.312.6: it never opened
                expect("a task's page in the Work Log opens, with the way back and no error", page.locator('#worklog-dialog button:has-text("Back to the search")').count() == 1 and page.locator('.toast.error').count() == 0); look('task-history', '#worklog-dialog')
            except Exception as e:
                arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
                try: page.screenshot(path=str(out / f'{width}-{scheme}-read-stopped.png'))
                except Exception: pass
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


DIAGRAM_SAW = r"""sel => { const root = document.querySelector(sel), out = []; let words = 0, worst = 0, who = '';
  for (const s of root.querySelectorAll('.dg-svg')) {
    const boxes = [...s.querySelectorAll('.dg-box, .dg-note')].map(b => b.getBBox());
    for (const t of s.querySelectorAll('text:not(.dg-count)')) { const b = t.getBBox(), x = b.x + b.width / 2, y = b.y + b.height / 2, near = boxes.filter(r => x > r.x && x < r.x + r.width && y > r.y && y < r.y + r.height).sort((p, q) => p.width - q.width)[0]; if (!near) continue; words++; const by = Math.max(near.x - b.x, b.x + b.width - near.x - near.width); if (by > worst || !who) { worst = Math.max(worst, by); who = t.textContent; } }
    const r = s.getBoundingClientRect(), v = s.parentElement.getBoundingClientRect(); out.push(`${Math.round(r.width)}x${Math.round(r.height)} of ${s.getAttribute('width')}x${s.getAttribute('height')} in ${Math.round(v.width)}x${Math.round(v.height)}`);
  }
  const bar = root.querySelector('.dg-bar'), b = bar ? [...bar.querySelectorAll('button')].filter(x => x.getClientRects().length).map(x => { const r = x.getBoundingClientRect(); return x.textContent + ' ' + [r.left, r.width, r.height].map(Math.round).join('/'); }) : [];
  const t = root.querySelector('.dg-svg text'), x = root.querySelector('.dg-svg .dg-box'), css = n => n ? getComputedStyle(n).fill : 'none';
  return {pictures: out, words, over: Math.round(worst * 10) / 10, who: who.slice(0, 40), bar: b, colours: css(t) + ' on ' + css(x), asText: root.querySelectorAll('.dg-not').length, waiting: root.textContent.includes('Drawing')}; }"""


def diagrams_pass(browser, url, out, problems, store):
    """1.303.0: diagrams in Markdown (static/js/diagram-draw.js): drawn in the preview of a file, as text and back, More, saved as SVG and PNG, large with mouse, fingers and keys,
    and every diagram of the corpus with the words measured in the real page. A page's script errors and PROBE's findings stop the release, the rest is advice."""
    corpus = (ROOT / 'portal_tests' / 'diagrams_corpus.md').read_text(encoding='utf-8'); blocks = [b.split('```')[0] for b in corpus.split('```mermaid\n')[1:]]; fence = lambda b: '```mermaid\n' + b + '```\n\n'
    p = store.create_project('Diagram check', 'For the layout check')['id']
    store.patch_files(p, 0, 'Diagrams', [{'path': 'plan.md', 'content': '# A plan\n\nSome words.\n\n' + fence(blocks[2]) + 'And how it signs in:\n\n' + fence(blocks[12]) + fence(blocks[1]) + fence(blocks[21]) + fence('gitGraph\n commit\n') + 'The end.\n'}, {'path': 'all.md', 'content': corpus}])
    for width in (390, 980, 1400):
        for scheme in ('dark', 'light'):
            touch = width < 1000
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch, is_mobile=width == 390); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} diagrams'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
            page.on('dialog', lambda d: d.dismiss())
            say = lambda what: arranged.append(f'{tag}: {what}')

            def want(ok, what): say(('as expected: ' if ok else 'NOT AS EXPECTED: ') + what)

            def look(where):
                checked[0] += 1; page.wait_for_timeout(300); page.screenshot(path=str(out / f'{width}-{scheme}-diagrams-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()
            try:
                press = page.tap if touch else page.click
                page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate("async p => { try { localStorage.setItem('aihub.md.view', 'rendered'); } catch (e) {} await openProject(p); showPane('files'); }", p); page.wait_for_load_state('networkidle')
                page.evaluate("async () => { await selectFile('plan.md', null); }"); box = '#file-dialog-body' if page.evaluate("document.getElementById('file-dialog').open") else '#file-pane-body'
                page.wait_for_selector(box + ' .dg-svg'); until(page, f"document.querySelectorAll('{box} .dg-svg').length === 4 && !document.querySelector('{box}').textContent.includes('Drawing')"); look('file')
                seen = page.evaluate(DIAGRAM_SAW, box); say(f'plan.md: {seen}'); want(seen['over'] <= 1 and seen['asText'] == 1, f"words stay in their boxes (worst {seen['over']}px, \"{seen['who']}\"), and the kind that is not drawn stands as text")
                say('sideways: ' + str(page.evaluate("b => [...document.querySelectorAll(b + ' .dg-view')].map(v => v.scrollWidth - v.clientWidth)", box)))
                fig = box + ' .dg >> nth=0'; press(fig + ' >> button:has-text("Show the text")'); page.wait_for_selector(box + ' .dg-source pre'); look('text'); press(fig + ' >> button:has-text("Show the diagram")'); page.wait_for_selector(box + ' .dg-source', state='detached')
                press(fig + ' >> .more-menu > button'); page.wait_for_selector(box + ' .hc-menu:not([hidden])'); look('more')
                r = page.evaluate("b => { const r = document.querySelector(b + ' .hc-menu:not([hidden])').getBoundingClientRect(); return [r.left, r.right, innerWidth].map(Math.round); }", box); want(r[0] >= 0 and r[1] <= r[2], f'the menu is inside of the window ({r})')
                for n, kind in enumerate(('SVG', 'PNG')):
                    if n: press(fig + ' >> .more-menu > button'); page.wait_for_selector(box + ' .hc-menu:not([hidden])')
                    with page.expect_download() as d: press(f'{box} .hc-menu:not([hidden]) button:has-text("Save as {kind}")')
                    to = out / f'{width}-{scheme}-diagrams-saved.{kind.lower()}'; d.value.save_as(str(to)); raw = to.read_bytes(); want(raw.startswith(b'<?xml') and b'color(' not in raw and b'class=' not in raw if kind == 'SVG' else raw.startswith(b'\x89PNG') and len(raw) > 3000, f'saved {d.value.suggested_filename}, {len(raw)} bytes')
                press(fig + ' >> button:has-text("Large")'); page.wait_for_selector('#dg-dialog[open] .dg-svg'); page.wait_for_timeout(350); look('large'); cam = lambda: page.evaluate("(({x, y, z}) => [x, y, z])(document.getElementById('dg-dialog')._bd.cam)")
                a = cam(); mx, my = width / 2, 450
                if touch:
                    cdp = ctx.new_cdp_session(page); send = lambda kind, *at: cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y, 'id': i} for i, (x, y) in enumerate(at)]})
                    send('touchStart', (mx, my))
                    for i in range(1, 9): send('touchMove', (mx + 5 * i, my + 5 * i)); page.wait_for_timeout(16)
                    send('touchEnd'); page.wait_for_timeout(100); b = cam(); want(b[0] > a[0] + 15 and b[1] > a[1] + 15, f'a finger moved it ({a} to {b})')
                    send('touchStart', (mx - 40, my), (mx + 40, my))
                    for i in range(1, 9): send('touchMove', (mx - 40 - 6 * i, my), (mx + 40 + 6 * i, my)); page.wait_for_timeout(16)
                    send('touchEnd'); page.wait_for_timeout(100); c = cam(); want(c[2] > b[2] * 1.5, f'two fingers made it larger ({b[2]:.2f} to {c[2]:.2f})')
                else:
                    page.mouse.move(mx, my); page.mouse.down(); page.mouse.move(mx + 60, my + 40, steps=6); page.mouse.up(); b = cam(); want(b[0] > a[0] + 30, f'the mouse moved it ({a} to {b})'); page.mouse.wheel(0, -240); page.wait_for_timeout(150); say(f'the wheel: {b[2]:.2f} to {cam()[2]:.2f}')
                look('zoomed'); page.focus('.dg-stage'); page.keyboard.press('+'); c = cam(); page.keyboard.press('1'); d2 = cam(); want(d2[2] != c[2], f'plus and 1 ({c[2]:.2f}, then {d2[2]:.2f})'); page.keyboard.press('Escape'); page.wait_for_selector('#dg-dialog', state='detached')
                want(page.is_visible(box), 'Escape closed only the large one'); say('the keyboard is on: ' + str(page.evaluate("document.activeElement.textContent.slice(0, 20)")))
                if width == 1400 or scheme == 'dark':   # every diagram of the corpus, its words measured with this browser's own letters
                    t0 = time.monotonic(); page.evaluate("async () => { await selectFile('all.md', null); }"); until(page, f"document.querySelectorAll('{box} .dg').length > 40 && !document.querySelector('{box}').textContent.includes('Drawing')", 40); took = time.monotonic() - t0; page.wait_for_timeout(200)
                    seen = page.evaluate(DIAGRAM_SAW, box); want(seen['over'] <= 1 and not seen['asText'], f"all {len(seen['pictures'])} of the corpus in {took:.1f} s, {seen['words']} lines of words in boxes, worst {seen['over']}px over (\"{seen['who']}\"), {seen['asText']} as text")
                    if width == 1400:
                        for k in range(0, len(blocks), 6): page.evaluate("([b, k]) => document.querySelectorAll(b + ' .dg')[k].scrollIntoView()", [box, k]); page.wait_for_timeout(120); page.screenshot(path=str(out / f'{width}-{scheme}-diagrams-corpus-{k}.png'))
            except Exception as e:
                say(f'this pass stopped early ({type(e).__name__}: {why(e)})')
                try: page.screenshot(path=str(out / f'{width}-{scheme}-diagrams-stopped.png'))
                except Exception: pass
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


# 1.304.0: the editor's own row, find bar, preview, draft and the choice between two changes, used with a mouse at 1400 and by touch at 390 and 980.
EDITOR_SAW = """() => { const d = document.querySelector('#file-editor[open]'); if (!d) return 'no editor'; const r = e => { if (!e || !e.getClientRects().length) return 'none'; const b = e.getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round).join('/'); };
  const D = d.getBoundingClientRect(), out = [...d.querySelectorAll('button,input')].filter(b => b.getClientRects().length && (b.getBoundingClientRect().left < D.left - 1 || b.getBoundingClientRect().right > D.right + 1)).map(b => b.textContent || b.ariaLabel);
  return `editor ${r(d)}, row ${r(d.querySelector('.ed2-tools'))}, bar ${r(d.querySelector('.ed2-bar'))}, text ${r(d.querySelector('.ed-code'))}, preview ${r(d.querySelector('.ed2-view'))}, mark ${r(d.querySelector('.ed2-marks .on'))}, sticks out ${out.length ? out.join(', ') : 'none'}`; }"""


def editor_tools_pass(browser, url, out, problems, store):
    """1.304.0: A better editor (static/js/editor-tools.js): opens at the line that was read, find and replace with Undo, wrap, preview with a pasted picture, a draft over a reload, both changed the
    same line, save. Script errors and PROBE's findings stop the release; the rest is advisory, each expectation by name."""
    p = store.create_project('Editor tools check', 'For the layout check')['id']; names = [f'{w}-{s}' for w in (390, 980, 1400) for s in ('dark', 'light')]
    code = '\n'.join(f'def step_{i}(total):\n    return total + {i}  # ' + 'words ' * (i % 25) for i in range(1, 201)) + '\n'
    prose = '# Notes\n\nThe line that two people change.\n\n' + '\n\n'.join(f'## Part {i}\n\nParagraph {i} ' + 'has a few words and goes on for a while ' * (i % 6 + 1) for i in range(1, 31)) + '\n\n- [ ] one\n- two\n'
    store.patch_files(p, 0, 'Files', [{'path': f'{n}.{e}', 'content': t} for n in names for e, t in (('py', code), ('md', prose))] + [{'path': 'big.txt', 'content': ''.join(f'line {i} of a long file with some words\n' for i in range(1, 20001))}])
    text = lambda f: store.read_file(p, f, include_base64=False)['text']
    for name in names:
        width, scheme = int(name.split('-')[0]), name.split('-')[1]; touch = width < 1400
        ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} editor tools'
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('dialog', lambda d: d.accept() if d.type == 'beforeunload' else d.dismiss())

        def look(where):
            checked[0] += 1; page.wait_for_timeout(300); page.screenshot(path=str(out / f'{width}-{scheme}-editor-tools-{where}.png'))
            for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
            errors.clear(); arranged.append(f'{tag} {where}: {page.evaluate(EDITOR_SAW)}')

        def want(ok, what): arranged.append(f'{tag}: {"seen to work" if ok else "NOT AS EXPECTED"}: {what}')
        value = lambda: page.evaluate("document.querySelector('#file-editor .ed-ta').value")
        gone = "!document.querySelector('#file-editor[open]')"
        try:
            press = page.tap if touch else page.click
            page.goto(url); page.wait_for_load_state('networkidle')

            def edit(path, down=0):
                page.evaluate("async p => { await openProject(p); showPane('files'); }", p); page.wait_for_load_state('networkidle'); page.evaluate('async f => { await selectFile(f, null); }', path); page.wait_for_timeout(300)
                dlg = page.evaluate("document.getElementById('file-dialog').open"); box, button = ('file-dialog-body', '#file-dialog-edit') if dlg else ('file-pane-body', '#file-pane-edit'); page.wait_for_selector(button)
                if down: page.evaluate("([b, n]) => { const x = document.getElementById(b), s = ed2Scroller(x.querySelector('pre,.md-body')); if (s) s.scrollTop = n; else x.querySelector('pre,.md-body').scrollIntoView(); }", [box, down]); page.wait_for_timeout(200)
                at = page.evaluate('b => ed2At(document.getElementById(b))', box); press(button); page.wait_for_selector('#file-editor[open] .ed-ta', state='attached'); page.wait_for_timeout(600); return at
            # 1. opens where it was read; find, replace, undo
            at = edit(f'{name}.py', 3000); caret = page.evaluate('edPos(ed.ta.value, ed.ta.selectionStart).line'); inside = page.evaluate('(() => { const w = ed2Spot(ed, ed.ta.selectionStart); return w.top >= ed.ta.scrollTop - 2 && w.top < ed.ta.scrollTop + ed.ta.clientHeight; })()')
            want(bool(at) and at['line'] > 5 and at['line'] == caret and inside, f'Edit opens at the line that was on top: {at}, caret on {caret}, on screen {inside}')
            before = value(); press('#file-editor .ed2-tools button:text-is("Find")') if touch else page.keyboard.press('Control+f'); page.wait_for_selector('#ed2-bar:not([hidden])'); page.keyboard.type('TOTAL'); page.wait_for_timeout(300); page.keyboard.press('Enter'); look('find')
            m = page.evaluate("(() => { const m = document.querySelector('.ed2-marks .on'), t = ed.ta.getBoundingClientRect(); if (!m) return null; const r = m.getBoundingClientRect(); return [Math.round(r.top - t.top), Math.round(t.height), m.textContent]; })()")
            want(bool(m) and 0 <= m[0] < m[1] and m[2].lower() == 'total', f"a match is marked on screen: {m}, \"{page.inner_text('.ed2-said')}\"")
            press('#ed2-bar .ed2-row:not([hidden]) button:text-is("Replace")'); page.fill('#ed2-bar input[aria-label="Replace with"]', 'sum_so_far'); press('#ed2-bar button:text-is("Replace all")'); page.wait_for_timeout(300); look('replaced'); swapped = value()
            page.focus('#file-editor .ed-ta'); page.keyboard.press('Control+z'); page.wait_for_timeout(200); want(swapped.count('sum_so_far') == 400 and value() == before, f"Replace all changed {swapped.count('sum_so_far')} of 400, and Ctrl+Z put the text back: {value() == before}")
            page.keyboard.press('Escape'); want(not page.is_visible('#ed2-bar') and page.is_visible('#file-editor'), 'Escape closes the bar and not the editor')
            page.keyboard.press('Control+g'); page.wait_for_selector('#ed2-bar .ed2-line'); page.keyboard.type('250'); look('line'); page.keyboard.press('Enter'); page.wait_for_timeout(200); want('Line 250' in (page.text_content('.ed-pos') or ''), 'Go to line 250: ' + (page.text_content('.ed-pos') or ''))
            press('#file-editor button[aria-label="Wrap long lines"]'); page.wait_for_timeout(300); look('wrap-turned'); press('#file-editor button[aria-label="Wrap long lines"]'); press('#file-editor .ed-actions button:text-is("Close")'); page.wait_for_timeout(500); want(page.evaluate(gone), 'closes without a question when nothing is changed')
            # 2. Markdown: wrap, preview, a picture, a draft over a reload
            at = edit(f'{name}.md', 900); caret = page.evaluate('edPos(ed.ta.value, ed.ta.selectionStart).line'); want(bool(at) and at['line'] == caret > 3, f'a drawn page opens at its line: {at}, caret on {caret}: ' + page.evaluate("ed.ta.value.split('\\n')[edPos(ed.ta.value, ed.ta.selectionStart).line - 1].slice(0, 40)"))
            sizes = page.evaluate("(() => { const w = ed2Spot(ed, ed.ta.value.length); return [Math.round(w.top + w.high), ed.ta.scrollHeight, ed.wrap, ed.ta.scrollWidth - ed.ta.clientWidth]; })()"); want(sizes[2] and sizes[3] <= 1 and abs(sizes[1] - sizes[0]) < 60, f'wrapped text is measured as it is drawn (end of the text, height of the box, wrap, sideways): {sizes}')
            press('#file-editor .ed2-tools button:text-is("Preview")'); page.wait_for_selector('.ed2-view .md-h1'); look('preview'); both = page.is_visible('#file-editor .ed-code'); want(both == (page.evaluate("document.querySelector('.ed2-work').clientWidth") >= 860), f'text beside the preview: {both}')
            press('#file-editor .ed2-tools button:text-is("Write")'); press('#ed2-format'); page.wait_for_selector('#ed2-format-menu:not([hidden])'); look('format'); page.keyboard.press('Escape')
            page.evaluate("""() => { const b = atob('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='), u = Uint8Array.from(b, c => c.charCodeAt(0)), t = new DataTransfer(); t.items.add(new File([u], 'image.png', {type: 'image/png'}));
              const i = ed.ta.value.indexOf('The line that two'); ed.ta.focus(); ed.ta.setSelectionRange(i, i); ed.ta.dispatchEvent(new ClipboardEvent('paste', {clipboardData: t, bubbles: true, cancelable: true})); }"""); page.wait_for_timeout(700)
            linked = '![Screenshot](screenshot-' in value(); press('#file-editor .ed2-tools button:text-is("Preview")'); page.wait_for_timeout(500); drawn = page.evaluate("(() => { const i = document.querySelector('.ed2-view img'); return i ? i.naturalWidth : -1; })()"); want(linked and drawn == 1, f'a pasted picture is in the text ({linked}) and drawn in the preview ({drawn})'); press('#file-editor .ed2-tools button:text-is("Write")')
            page.evaluate("() => { ed.ta.focus(); const i = ed.ta.value.indexOf('two people'); ed.ta.setSelectionRange(i, i + 3); }"); page.keyboard.type('MY'); page.keyboard.press('Control+End'); page.keyboard.press('Backspace'); page.keyboard.press('Enter'); page.keyboard.type('three'); listed = value().endswith('- two\n- three'); want(listed, 'Enter goes on with the list: ' + repr(value()[-20:]))
            typed = value(); page.wait_for_timeout(900); page.reload(); page.wait_for_load_state('networkidle'); edit(f'{name}.md'); page.wait_for_selector('.ed-notes button:text-is("Start fresh")'); look('back'); want(value() == typed, 'after a reload what was typed is back')
            # 3. somebody else changed the same line; both; review; save
            store.patch_files(p, store.get_project(p, history=False)['revision'], 'Somebody else', [{'path': f'{name}.md', 'content': text(f'{name}.md').replace('two people', 'THREE people')}])
            press('#file-editor .ed-actions .primary'); page.wait_for_selector('.ed2-place'); look('choose'); press('.ed2-place button:text-is("Both")'); page.wait_for_selector('#file-editor .ed-actions .primary:not([hidden])'); press('#file-editor .ed-actions .primary'); page.wait_for_selector('.ed-diff'); look('review'); press('#file-editor .ed-actions .primary'); until(page, gone)
            now = text(f'{name}.md'); want('THREE people' in now and 'MY people' in now and '- three' in now, 'both changes and the rest are saved'); want(page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('aihub.editor.draft')).length") == 0, 'the draft is gone after the save')
            # 4. who wrote this, Edit from here
            page.wait_for_timeout(800); page.evaluate("for (const d of document.querySelectorAll('dialog[open]')) d.close()"); page.evaluate("async p => { await openProject(p); showPane('files'); }", p); page.evaluate('async f => { await selectFile(f, null); }', f'{name}.py'); box, who = ('#file-dialog-body', '#file-dialog-who') if page.evaluate("document.getElementById('file-dialog').open") else ('#file-pane-body', '#file-pane-who')
            page.wait_for_selector(who); page.wait_for_timeout(400); press(who); page.wait_for_selector(box + ' .ww-line'); press(box + ' .ww-line >> nth=7'); page.wait_for_selector(box + ' .ww-card'); press(box + ' .ww-card button:has-text("Edit from here")'); page.wait_for_selector('#file-editor[open]'); page.wait_for_timeout(500); want('Line 8,' in (page.text_content('.ed-pos') or ''), 'Edit from here opens line 8: ' + (page.text_content('.ed-pos') or '')); press('#file-editor .ed-actions button:text-is("Close")'); page.wait_for_timeout(500)
            if name == '1400-dark':   # 20,000 lines: how long a key takes until the next picture
                page.evaluate("async p => { const g = await api('get_project', {project_id: p, history: false}); await edOpen({project_id: p, revision: g.revision, path: 'big.txt', hash: g.manifest['big.txt'], parts: false}, false, false, {line: 15000, how: 'hit'}); }", p); page.wait_for_timeout(1200)
                each = page.evaluate("""async () => { const out = []; ed.ta.focus(); for (let i = 0; i < 12; i++) { const t = performance.now(); document.execCommand('insertText', false, i % 4 === 3 ? '\\n' : 'x'); await new Promise(r => requestAnimationFrame(() => setTimeout(r, 0))); out.push(Math.round(performance.now() - t)); } return out; }"""); want(sorted(each)[6] < 150, f'typing at line 15,000 of 20,000, ms a key until drawn: {each}'); look('long')
        except Exception as e:
            arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            try: page.screenshot(path=str(out / f'{width}-{scheme}-editor-tools-stopped.png'))
            except Exception: pass
        finally:
            for x in errors: problems.append(f'{tag}: {x}')
            ctx.close()


# 1.305.0: My words, drafts and Use again (static/js/my-words.js, drafts.js, use-again.js). Where the list stands, and whether a press on each line of it lands on that line.
WORDS_AT = r"""() => { const n = document.querySelector('.wd-list'); if (!n) return null; const r = n.getBoundingClientRect(), b = document.activeElement.getBoundingClientRect();
  const lands = [...n.querySelectorAll('.wd-item')].map(o => { const q = o.getBoundingClientRect(), y = q.top + q.height / 2; return y < r.top || y > r.bottom ? 'scrolled' : o.contains(document.elementFromPoint(q.left + q.width / 2, y)); });
  return {list: [r.left, r.top, r.width, r.height].map(Math.round), box: [b.left, b.top, b.width, b.height].map(Math.round), window: [innerWidth, innerHeight], inside: r.left >= 0 && r.top >= 0 && r.right <= innerWidth + 1 && r.bottom <= innerHeight + 1, lands, low: Math.round(Math.min(...[...n.querySelectorAll('.wd-item')].map(o => o.getBoundingClientRect().height))),
    names: [...n.querySelectorAll('.wd-item')].map(o => o.textContent.slice(0, 40)), chosen: (n.querySelector('[aria-selected=true]') || {textContent: ''}).textContent.slice(0, 30), top: !!n.matches(':popover-open')}; }"""


MESSAGE_AT = """s => { const d = document.querySelector(s), t = (d.scrollTop = d.scrollHeight, notice('Fill in the title first, then press Add again.', true)); if (!t) return null; for (const a of t.getAnimations()) a.finish();
  const r = t.getBoundingClientRect(), b = d.getBoundingClientRect(), last = [...d.querySelectorAll('.actions')].pop().querySelectorAll('button'), hit = n => { const x = n.getBoundingClientRect(); return x.width && x.left < r.right && x.right > r.left && x.top < r.bottom && x.bottom > r.top; };
  const got = {covers: [...last].filter(hit).map(n => n.textContent).join(), whole: r.left >= b.left && r.right <= b.right + 1 && r.bottom <= b.bottom + 1 && r.height > 20, at: [r.top, r.bottom, b.bottom].map(Math.round)}; t.remove(); return got; }"""


def type_once_pass(browser, url, out, problems, store):
    """1.305.0: a person types / in the board's box and in Talk, loses the page, finds the words back, uses a task again and comes back to a project's tab. As lines_pass."""
    p, other = (store.create_project(n, 'For the layout check')['id'] for n in ('Type it once check', 'Another project for it')); store.patch_files(p, 0, 'A file', [{'path': 'a.md', 'content': '# A'}])
    for width, height, scheme, touch in ((1400, 900, 'dark', False), (1400, 900, 'light', False), (980, 740, 'light', True), (980, 740, 'dark', False), (390, 740, 'dark', True), (390, 740, 'light', True)):
        ctx = browser.new_context(viewport={'width': width, 'height': height}, color_scheme=scheme, has_touch=touch); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} type once'
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        page.on('dialog', lambda d: d.dismiss())

        def look(where):
            checked[0] += 1; page.wait_for_timeout(300); page.screenshot(path=str(out / f'{width}-{scheme}-type-once-{where}.png'))
            for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
            errors.clear()

        def expect(ok, what): arranged.append(f'{tag}: {"as expected" if ok else "NOT AS EXPECTED"}: {what}')

        def listed(where):
            page.wait_for_selector('.wd-list .wd-item'); page.wait_for_timeout(150); got = page.evaluate(WORDS_AT); arranged.append(f'{tag} {where}: {got}'); expect(bool(got) and got['inside'] and all(got['lands']), where + ': the list is in the window and each line takes its own press'); return got or {}
        press = page.tap if touch else page.click; detail = '#board-add-dialog textarea'; value = lambda s=detail: page.input_value(s)
        try:
            page.goto(url); page.wait_for_load_state('networkidle')
            page.evaluate("""async () => { for (const w of (await api('my_words_list')).words) await api('my_words_remove', {id: w.id});
              for (const [n, t] of [['Read the start page', 'Read the start page first, make no new files, and end with what you did not check.'], ['Fix something', 'Fix {{what}} and say how.'], ['A very long name for something short, as people do', 'Short'], ['Home visit', 'Water the plants']]) await api('my_words_save', {name_text: n, words_text: t}); }""")
            page.evaluate("view('board')"); page.wait_for_load_state('networkidle'); page.evaluate('boardAdd()'); page.wait_for_selector('#board-add-dialog[open]'); page.wait_for_timeout(500); page.fill('#board-add-dialog input', 'A shelf for the shop')
            # 1.307.0: a message in a pop-up that scrolls and in a short one: under the buttons, whole, and gone again
            for box in ('#board-add-dialog', '#hub-reauth'):
                if box == '#hub-reauth': page.evaluate('stepUp()'); page.wait_for_selector(box + '[open]')
                got = page.evaluate(MESSAGE_AT, box); page.wait_for_timeout(100); expect(bool(got) and not got['covers'] and got['whole'], f'a message in {box} lies on no button: {got}')
                if box == '#hub-reauth': page.click(box + ' .ghost'); page.wait_for_selector(box, state='detached')
            press(detail); page.keyboard.type('/'); listed('the list on /'); look('list'); page.keyboard.type('re'); page.wait_for_timeout(150); got = listed('after /re'); expect('Read the start page' in str(got.get('chosen')), 'the one that fits is chosen')
            if touch: page.locator('.wd-list .wd-item').first.tap()
            else: page.keyboard.press('Enter')
            until(page, "!document.querySelector('.wd-list')"); expect(value().startswith('Read the start page first') and value().endswith('did not check.'), 'the text is in the box: ' + repr(value()[:60])); expect(page.evaluate("document.activeElement.tagName") == 'TEXTAREA', 'the box still has the keyboard')
            page.keyboard.type(' /fix'); listed('the second one, after a space'); page.keyboard.press('Enter'); page.wait_for_selector('.pb-dialog[open]'); look('blank'); page.fill('.pb-dialog input', 'the door'); press('.pb-dialog button[type=submit]'); page.wait_for_selector('.pb-dialog', state='detached'); expect('Fix the door and say how.' in value(), 'the blank was asked for and filled in')
            page.keyboard.type(' /home'); page.wait_for_timeout(200); page.keyboard.press('Enter'); page.wait_for_timeout(100); expect(value().endswith('/home\n'), 'a folder stays a folder: ' + repr(value()[-20:]))
            page.keyboard.type('/'); page.wait_for_selector('.wd-list'); page.keyboard.press('Escape'); page.wait_for_timeout(450); expect(value().endswith('/') and page.evaluate("document.getElementById('board-add-dialog').open && !document.querySelector('.wd-list')"), 'Escape closes the list alone and leaves the /')
            page.locator('#board-add-dialog select').filter(has=page.locator(f'option[value="{p}"]')).first.select_option(p); page.wait_for_timeout(150); said = page.inner_text('#board-add-dialog .wd-goes'); expect('Type it once check' in said, 'beside Add: ' + repr(said)); was = value()
            page.reload(); page.wait_for_load_state('networkidle'); page.evaluate("view('board')"); page.wait_for_load_state('networkidle'); page.evaluate('boardAdd()'); page.wait_for_selector('#board-add-dialog[open]'); page.wait_for_timeout(500); look('back')
            expect(value() == was and page.input_value('#board-add-dialog input') == 'A shelf for the shop' and 'Type it once check' in page.inner_text('#board-add-dialog .wd-goes'), 'after a reload: title, detail and project are back')
            press('#board-add-dialog button:has-text("Start fresh")'); page.wait_for_timeout(150); expect(value() == '', 'Start fresh empties it'); page.keyboard.press('Escape'); page.wait_for_selector('#board-add-dialog:not([open])', state='attached')
            page.evaluate("talkNew()"); page.wait_for_selector('.talk-box textarea'); page.wait_for_load_state('networkidle'); press('.talk-box textarea'); page.keyboard.type('/re'); listed('in Talk'); look('talk'); sent = page.evaluate("document.querySelectorAll('.talk-turn').length"); page.keyboard.press('Enter'); page.wait_for_timeout(500)
            expect(value('.talk-box textarea').startswith('Read the start page first') and page.evaluate("document.querySelectorAll('.talk-turn').length") == sent, 'in Talk Enter puts the text in and sends nothing'); page.fill('.talk-box textarea', '')
            page.evaluate("openHubSettings('general', 'settings-my-words')"); page.wait_for_selector('#settings-my-words .token-row'); page.wait_for_timeout(500); look('settings'); arranged.append(f"{tag} settings: {page.evaluate('[...document.querySelectorAll(`#settings-my-words .token-row`)].map(r => Math.round(r.getBoundingClientRect().width) + `x` + Math.round(r.getBoundingClientRect().height))')}")
            id = page.evaluate("async p => { const t = await api('board_task_add', {title: 'Paint the shelf', detail: 'Blue, two coats', project_id: p, priority: 1, kind: 'item'}); await api('board_task_set', {id: t.id, status: 'cancelled'}); return t.id; }", p)
            page.evaluate("async id => { view('board'); await boardRefresh(); await boardOpen(id); }", id); page.wait_for_selector('#board-task-dialog[open]'); page.wait_for_timeout(400); again = '#board-task-actions button:has-text("Use again")'
            if not page.is_visible(again): press('#board-task-more')
            look('task'); press(again); page.wait_for_selector('#board-add-dialog[open]'); page.wait_for_timeout(400); look('again'); expect(page.input_value('#board-add-dialog input') == 'Paint the shelf' and value() == 'Blue, two coats' and 'Type it once check' in page.inner_text('#board-add-dialog .wd-goes'), 'Use again fills in the box'); page.keyboard.press('Escape'); page.wait_for_timeout(400)
            page.evaluate("id => { const d = document.getElementById('board-task-dialog'); if (d.open) shut(d); return api('board_task_remove', {id}); }", id)
            page.evaluate('p => openProject(p)', p); page.wait_for_load_state('networkidle'); press('#tab-files'); page.wait_for_timeout(200); page.evaluate('p => openProject(p)', other); page.wait_for_load_state('networkidle'); expect(page.is_visible('#pane-overview'), 'another project opens on Overview')
            page.evaluate('p => openProject(p)', p); page.wait_for_load_state('networkidle'); expect(page.is_visible('#pane-files'), 'the project opens on the tab used last')
            page.evaluate("p => { location.hash = '#project/' + p; }", other); page.wait_for_timeout(600); page.evaluate("p => { location.hash = '#project/' + p; }", p); page.wait_for_timeout(900); expect(page.is_visible('#pane-overview'), 'a link to the project still means Overview')
            page.evaluate("() => { const n = document.createElement('p'); n.id = 'again-overview'; n.textContent = 'For the check'; document.getElementById('pane-overview').prepend(n); }"); page.wait_for_selector('#tab-overview .wd-look'); look('mark'); arranged.append(f"{tag} the mark: {page.evaluate('(r => [r.width, r.height].map(Math.round))(document.querySelector(`.wd-look`).getBoundingClientRect())')}")
        except Exception as e:
            arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
            try: page.screenshot(path=str(out / f'{width}-{scheme}-type-once-stopped.png'))
            except Exception: pass
        finally:
            for x in errors: problems.append(f'{tag}: {x}')
            ctx.close()


def plugins_pass(browser, url, out, problems, store):
    """1.310.0: a plugin's screen (static/js/plugin-host.js) with the starter plugin of docs/plugin-starter: its tab on a project, the page of its own, its row and settings, and turned off while
    it is open. As lines_pass; that the screen really starts in its locked frame counts as a problem when it does not, since no other test sees it in a browser."""
    import base64, io, zipfile
    from contextlib import suppress
    folder = ROOT / 'docs' / 'plugin-starter'
    if not (folder / 'plugin.json').is_file(): arranged.append('plugin screens: no docs/plugin-starter here'); return
    held = io.BytesIO(); manifest = json.loads((folder / 'plugin.json').read_text(encoding='utf-8')); pid = manifest['id']
    with zipfile.ZipFile(held, 'w') as z:
        for f in sorted(folder.rglob('*')):
            if f.is_file(): z.write(f, f.relative_to(folder).as_posix())
    p = store.create_project('Plugin screen check', 'For the layout check')['id']; store.patch_files(p, 0, 'Files', [{'path': 'README.md', 'content': '# Sample\n'}])
    store.plugin_install(zip_b64=base64.b64encode(held.getvalue()).decode())
    row = lambda: next(x for x in store.plugins_list()['plugins'] if x['id'] == pid)
    store.plugin_settings_set(pid, app_projects='all'); store.plugin_turn_on(pid, approve=row()['needs'])
    own = next((s for s in manifest['app']['screens'] if s.get('where') == 'project'), manifest['app']['screens'][0]); pane = f"plugin.{pid}.{own['key']}"
    for width in WIDTHS:
        for scheme in SCHEMES:
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=width == 390); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} plugin screen'
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
            page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
            page.on('dialog', lambda d: d.dismiss())

            def look(where):
                checked[0] += 1; page.wait_for_timeout(350); page.screenshot(path=str(out / f'{width}-{scheme}-plugin-{where}.png'))
                for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
                errors.clear()

            def started(where):   # the screen has its line, the hub's colours and room; it reaches nothing of the page around it
                try: page.wait_for_function("() => { const s = document.querySelector('.ph-state'); return document.querySelector('.ph-frame') && s && s.hidden; }")
                except Exception: problems.append(f"{tag} {where}: the screen did not start: {page.evaluate('(document.querySelector(' + repr('.ph-state') + ') || {}).textContent')}"); return
                frame = page.query_selector('.ph-frame').content_frame()
                got = frame.evaluate("""async () => { await aihub.ready(); let out = 'reached'; try { void parent.document.title; } catch (e) { out = 'kept apart'; }
                  return {out, origin: self.origin, bg: getComputedStyle(document.documentElement).getPropertyValue('--bg').trim(), wide: document.documentElement.scrollWidth - innerWidth, w: innerWidth, h: innerHeight}; }""")
                if got['out'] != 'kept apart' or got['origin'] != 'null' or not got['bg']: problems.append(f'{tag} {where}: {got}')
                arranged.append(f'{tag} {where}: {got}')
            try:
                if not row()['active']: store.plugin_turn_on(pid, approve=row()['needs'])
                page.goto(url + f'#project/{p}/{pane}/~check=1'); page.wait_for_selector('.ph-frame'); started('tab'); look('tab')
                if not page.evaluate('location.hash').startswith(f'#project/{p}/{pane}'): arranged.append(f'{tag}: NOT AS EXPECTED: the address is {page.evaluate("location.hash")}')
                page.click('#tab-overview', force=True); page.click(f'[id="tab-{pane}"], #tab-plugins', force=True); page.wait_for_timeout(200)
                if page.locator('.ph-frame').count() != 1: arranged.append(f"{tag}: NOT AS EXPECTED: {page.locator('.ph-frame').count()} frames after going to and fro")
                page.evaluate("document.documentElement.dataset.palette = 'violet'"); page.wait_for_timeout(300); look('other-colours')
                alone = ctx.new_page(); alone.set_default_timeout(10000); alone.goto(url + f"static/plugin.html#{pid}/{own['key']}/{p}"); main_page, page = page, alone
                page.wait_for_selector('.ph-frame'); started('own-page'); look('own-page'); page.close(); page = main_page
                page.evaluate("async () => { openHubSettings(); document.getElementById('settings-tabs-plugins').click(); if (typeof pfAll === 'function') pfAll(true); }"); page.wait_for_selector('#plugins-list-body .token-row'); page.wait_for_load_state('networkidle')
                page.locator('#plugins-list-body > div', has_text=manifest['name']).first.locator('.row-actions button', has_text='Settings').first.click(); page.wait_for_selector(f'[id="plugins-app-projects-{pid}"]'); page.locator(f'[id="plugins-extra-{pid}"]').scroll_into_view_if_needed(); look('settings')
                page.evaluate("async p => { await openProject(p); }", p); page.wait_for_load_state('networkidle'); page.click(f'[id="tab-{pane}"], #tab-plugins', force=True); page.wait_for_selector('.ph-frame'); started('again')
                store.plugin_turn_off(pid); page.evaluate("for (const m of pluginTabsMounts.values()) { m.host.hide(); }"); page.evaluate("async () => { const f = Date.now; Date.now = () => f() + 60000; for (const m of pluginTabsMounts.values()) m.host.show(); Date.now = f; }")
                page.wait_for_selector('.ph-frame', state='detached'); look('turned-off')
            except Exception as e:
                arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
                with suppress(Exception): page.screenshot(path=str(out / f'{width}-{scheme}-plugin-stopped.png'))
            finally:
                for x in errors: problems.append(f'{tag}: {x}')
                ctx.close()


def paper_pdf():
    """A small real PDF of two pages, for the Research library."""
    pages = [[(20, 720, 'Deep Things in Shallow Water'), (11, 690, 'Jane Doe and John Smith'), (9, 670, 'arXiv:2001.01234v2  doi:10.1000/xyz.123'), (12, 630, 'Abstract'), (10, 612, 'We show a remarkable thing about the depth of water.')], [(10, 700, 'Second page. The result was clear, and it was new.')]]
    obj = ['<</Type/Catalog/Pages 2 0 R>>', '<</Type/Pages/Count 2/Kids[4 0 R 6 0 R]>>', '<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>']
    for i, lines in enumerate(pages):
        s = '\n'.join(f'BT /F1 {z} Tf 1 0 0 1 80 {y} Tm ({w}) Tj ET' for z, y, w in lines)
        obj += [f'<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F1 3 0 R>>>>/Contents {5 + 2 * i} 0 R>>', f'<</Length {len(s)}>>stream\n{s}\nendstream']
    text = '%PDF-1.4\n'; at = []
    for i, o in enumerate(obj): at.append(len(text)); text += f'{i + 1} 0 obj\n{o}\nendobj\n'
    return (text + f'xref\n0 {len(obj) + 1}\n0000000000 65535 f \n' + ''.join(f'{n:010} 00000 n \n' for n in at) + f'trailer\n<</Size {len(obj) + 1}/Root 1 0 R>>\nstartxref\n{len(text)}\n%%EOF').encode()


def own_plugins_pass(browser, url, out, store):
    """1.312.1: the plugins that come with the hub, each opened once wide and once on a phone. Everything it sees is printed and never counts as a problem: the library needs a download."""
    import base64
    from contextlib import suppress
    say = lambda x: arranged.append('own plugins: ' + x)
    SEEN = """() => { const show = n => n.getClientRects().length && getComputedStyle(n).visibility !== 'hidden', small = [...document.querySelectorAll('button,a[href],input,select,textarea')].filter(n => show(n) && n.type !== 'file' && n.type !== 'checkbox' && n.getBoundingClientRect().height < (innerWidth < 600 ? 36 : 24));
      return JSON.stringify({text: document.body.innerText.replace(/\\s+/g, ' ').slice(0, 420), tooWide: document.documentElement.scrollWidth - innerWidth, small: small.slice(0, 8).map(n => (n.innerText || n.getAttribute('aria-label') || n.tagName).slice(0, 30) + ' ' + Math.round(n.getBoundingClientRect().height)),
        out: [...document.querySelectorAll('button,p,h2,strong,input,textarea,canvas')].filter(n => show(n) && n.getBoundingClientRect().right > innerWidth + 1).slice(0, 5).map(n => n.tagName + ' ' + (n.innerText || n.className || '').slice(0, 30))}); }"""
    p = store.create_project('Own plugins check', 'For the layout check')['id']
    store.checkpoint(p, 0, 'Files', files={'papers/deep.pdf': base64.b64encode(paper_pdf()).decode(), 'README.md': base64.b64encode(b'# Sample\n').decode()})
    for pid, key in (('point-and-fix', 'fix'), ('research-library', 'library')):
        try:
            need = next(x for x in store.plugins_list()['plugins'] if x['id'] == pid)['needs']; store.plugin_settings_set(pid, app_projects='all'); store.plugin_turn_on(pid, approve=need)
            if pid == 'research-library':
                store.plugin_parts_get(pid)
                from hubstore import plugin_calls as pc   # 1.336.0: an agent adds the paper and marks words; the screen has to find their place
                it = pc.plugin_item_save(p, pid, 'papers', value=dict(file='papers/deep.pdf', title='Deep Things in Shallow Water', tags=['water']), _who='Codex')['id']; pc.plugin_item_save(p, pid, 'highlights', value=dict(paper=it, page=1, quote='The result was clear'), _who='Codex')
        except Exception as e: say(f'{pid} is not ready here ({why(e)})'); continue
        for width, scheme in ((1400, 'dark'), (390, 'light')):
            ctx = browser.new_context(viewport={'width': width, 'height': 900}, color_scheme=scheme, has_touch=width == 390); page = ctx.new_page(); page.set_default_timeout(12000); tag = f'{pid} {width}px'; errors = []
            page.on('pageerror', lambda e: errors.append('script error: ' + str(e))); page.on('console', lambda m: errors.append(f'console {m.type}: ' + m.text) if m.type in ('error', 'warning') else None); page.on('requestfailed', lambda r: errors.append(f'not loaded: {r.url} {r.failure}')); page.on('worker', lambda w: errors.append('worker: ' + w.url[:60]))

            def seen(where):
                page.wait_for_timeout(500); page.screenshot(path=str(out / f'{width}-{scheme}-own-{pid}-{where}.png')); say(f'{tag} {where}: {frame.evaluate(SEEN)}')
            try:
                page.goto(url + f'#project/{p}/plugin.{pid}.{key}'); page.wait_for_selector('.ph-frame'); page.wait_for_function("() => { const s = document.querySelector('.ph-state'); return s && s.hidden; }")
                frame = page.query_selector('.ph-frame').content_frame(); frame.wait_for_selector('#app button' if pid == 'point-and-fix' else '.rl-title'); seen('first')
                if pid == 'point-and-fix':
                    frame.evaluate("t => { const d = new DataTransfer(), b = Uint8Array.from(atob(t), c => c.charCodeAt(0)); d.items.add(new File([b], 'shot.png', {type: 'image/png'})); dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, cancelable: true})); }", base64.b64encode(page.screenshot()).decode()); frame.wait_for_selector('canvas.pf-canvas'); box = frame.query_selector('canvas.pf-canvas').bounding_box()
                    page.mouse.move(box['x'] + 20, box['y'] + 20); page.mouse.down(); page.mouse.move(box['x'] + 120, box['y'] + 60, steps=4); page.mouse.up(); frame.fill('dialog textarea', 'Make this larger'); page.wait_for_timeout(500); seen('mark')
                    frame.click('text=Keep this note'); frame.wait_for_selector('.pf-note img'); seen('note')
                    frame.click('text=Send the note'); page.wait_for_selector('dialog[open]'); page.wait_for_timeout(1000); page.screenshot(path=str(out / f'{width}-{scheme}-own-{pid}-send.png')); say(f"{tag} send: {page.evaluate('document.querySelector(' + repr('dialog[open]') + ').innerText.slice(0, 500)')!r}")
                    page.locator('dialog[open] button', has_text='Send').last.click(); frame.wait_for_selector('.pf-ask'); seen('sent')
                else:
                    frame.click('.rl-title'); frame.wait_for_selector('.rl-page canvas'); frame.wait_for_selector('.rl-page span'); seen('reader')
                    say(f"{tag} read {frame.evaluate('document.documentElement.dataset.reads')}, drawn: {frame.evaluate('JSON.stringify([...document.querySelectorAll(' + repr('.rl-page canvas') + ')].map(c => [c.width, c.height, [...c.getContext(' + repr('2d') + ').getImageData(0, 0, c.width, c.height).data].some((v, i) => i % 4 < 3 && v < 90)]))')}")
                    page.wait_for_timeout(1200); say(f"{tag} an agent's words, on page 2: {frame.evaluate('JSON.stringify([...document.querySelectorAll(' + repr('.rl-page i.rl-c-blue') + ')].map(n => [n.closest(' + repr('.rl-page') + ').dataset.page, n.style.left, n.style.top]))')} {frame.evaluate('(document.body.innerText.match(/Marked by an agent[^\\n]*/) || [' + repr('') + '])[0]')}")
                    frame.evaluate("""() => { const s = [...document.querySelectorAll('.rl-page span')].find(n => /remarkable/.test(n.textContent)), r = document.createRange(); r.selectNodeContents(s); getSelection().removeAllRanges(); getSelection().addRange(r); }"""); frame.wait_for_selector('.rl-bar:not([hidden])'); seen('selected')
                    frame.click('.rl-bar button'); page.wait_for_timeout(700); seen('highlighted')
            except Exception as e:
                say(f'{tag}: stopped early ({type(e).__name__}: {why(e)})')
                with suppress(Exception): page.screenshot(path=str(out / f'{width}-{scheme}-own-{pid}-stopped.png')); say(f"{tag}: shows {page.evaluate('document.querySelector(' + repr('.ph-state') + ').textContent')!r} {page.query_selector('.ph-frame').content_frame().evaluate(SEEN)}")
            finally:
                for x in dict.fromkeys(errors[:12]): say(f'{tag}: {x[:300]}')
                ctx.close()


def tester_drive_pass(browser, url, out):
    """1.322.0: the app tester's own browser part (client/aihubclient/tester_browser.py, app_tester.py) once for real, in this Chromium, against portal_tests/faulty_app.py. The model is a list of
    what to press; everything else is as on a computer. Advisory."""
    sys.path[:0] = [str(ROOT / 'client'), str(ROOT / 'portal_tests')]
    import faulty_app
    from aihubclient import app_tester as at, tester_browser as tb
    say = lambda x: arranged.append('app tester, its browser: ' + x)
    def expect(ok, what): say(('as expected: ' if ok else 'NOT AS EXPECTED: ') + what)
    srv, port = faulty_app.start(); other, closed = faulty_app.start(); wall = tb.Wall({port}); b = None; base = f'http://127.0.0.1:{port}'
    try:
        notes = []; b = tb.Browser(wall, dict(browser=browser.browser_type.executable_path, sandbox=False), notes.append); say(f"{b.version.get('product')}, {b.what}, notes {notes}")
        page = b.page(); page.open(base + '/'); got = page.look(); say(repr(got['text'])[:900]); ref = lambda name: next((int(l.split(']')[0].strip('[ ')) for l in page.look()['text'].split('\n') if l.strip().startswith('[') and json.dumps(name) in l), None)
        expect('Buy milk' in got['text'] and '# Notes' in got['text'], 'it reads the page'); got = [e for e in page.take() if not e.get('url', '').endswith('/favicon.ico')]; expect(got == [], f'a page without trouble says nothing: {got}')
        said = page.type(ref('New note'), 'Call Ann', True); got = page.look(); expect(not said and 'Home: Call Ann' in got['text'], f'typing and Enter: {said!r}'); expect(any(c['kind'] == 'odd-word' for c in page.checks()), 'it sees NaN')
        said = page.fill(ref('Kind'), 'Work'); page.type(ref('New note'), 'Tidy'); page.click(ref('Add')); expect(not said and 'Work: Tidy' in page.look()['text'], f'a list and a button: {said!r}')
        page.type(ref('New note'), 'x'); page.press('Escape'); expect('Emptied with Escape' in page.look()['text'], 'a key reaches the field')
        page.click(ref('Added')); expect('(ticked)' in page.look()['text'], 'a tick box')
        page.click(ref('Ask me')); got = page.take(); expect('You said yes' in page.look()['text'] and any(e['kind'] == 'dialog' for e in got), 'a question of the browser is answered with OK')
        page.click(ref('Sort')); got = page.take(); expect(any(e['kind'] == 'error' and 'undefinedThing' in e['text'] for e in got), f'a script error is heard: {got}')
        said = page.click(ref('At the end')); expect(not said and 'Pressed at the end' in page.look()['text'], f'a button far down: {said!r}')
        page.click(ref('In a new tab')); page.settle(); got = page.take(); expect(any(e['kind'] == 'tab' and e['url'].endswith('/other') for e in got), f'a new tab is caught: {got}')
        page.click(ref('Help')); got = page.look()['text']; expect('pop-up is open' in got and 'Sort' not in got, 'only what is in a pop-up shows'); said = page.click(ref('Close help')); expect('div' in str(said), f'what lies over a button is in the way: {said!r}'); page.press('Escape')
        page.size('phone'); page.settle(); expect(any(c['kind'] == 'sideways' and 'table' in c['what'] for c in page.checks()), f'too wide for a phone: {page.checks()}'); shot = page.picture(ref('Sort')); expect(bool(shot) and shot[:3] == b'\xff\xd8\xff', f'a picture, {len(shot or b"")} bytes'); (out / 'app-tester-saw.jpg').write_bytes(shot or b'')
        page.size('desktop'); page.open(base + '/about'); got = page.take(); expect(any(e['kind'] == 'failed' and e['status'] == 500 for e in got), 'an answer of 500 is heard'); expect(page.back() and 'Buy milk' in page.look()['text'], 'back')
        wrong = page.open(f'http://127.0.0.1:{closed}/'); expect('Buy milk' not in page.look()['text'] and '127.0.0.1' in wall.turned, f'another port of this computer stays shut: {wrong!r}'); page.open('http://example.com/'); expect('example.com' in wall.turned, 'so does every other site'); page.take(); b.close(); b = None
        class Hub:
            told = []
            @staticmethod
            def api(op, **a):
                Hub.told.append((op, a)); return dict(go=True, ratio=0, state='open')
        def think(text, system):
            shown = text.split('=== page ===')[1]; at_ = lambda n: next((int(l.split(']')[0].strip('[ ')) for l in shown.split('\n') if l.strip().startswith('[') and json.dumps(n) in l), 0); n = think.n = think.n + 1
            answer = (dict(again=True, ref=at_('Clear all')) if 'All notes are cleared' in shown and 'milk' in shown else dict(do=[dict(act='click', ref=at_('Clear all'))])) if 'has to be seen twice' in text else \
                dict(do=[dict(act='click', ref=at_('Clear all'))]) if n == 1 else dict(do=[dict(act='click', ref=at_('About'))], fault=dict(title='Clear all clears nothing', tried='Pressed Clear all', happened='It says that all notes are cleared, and they are still there', expected='An empty list', ref=at_('Clear all'), weight='wrong')) if n == 2 else dict(done=True, do=[])
            return json.dumps(answer), dict(input=1, output=1, cache_read=0, cache_write=0, model='x')
        think.n = 0; b = tb.Browser(wall, dict(browser=browser.browser_type.executable_path, sandbox=False)); r = at.Run(Hub, dict(run='at_x', name='Notes', steps=20, minutes=5, start='/'), [('web', port)], b.page(), wall, think); end = r.whole()
        found = [(a['fault']['kind'], a['fault']['width'], a['fault']['title'][:80], bool(a['picture'])) for op, a in Hub.told if op == 'app_test_fault']; say(f'a whole run: {r.n} steps, ended {end!r}, found {found}'); expect({k for k, *_ in found} >= {'tried', 'call', 'sideways'} and all(x[3] for x in found), 'it found the faults of the small app')
    except Exception as e:
        import traceback
        say(f'this pass stopped early ({type(e).__name__}: {str(e)[:200]}) at {traceback.extract_tb(e.__traceback__)[-1].name} line {traceback.extract_tb(e.__traceback__)[-1].lineno}, here line {traceback.extract_tb(e.__traceback__)[0].lineno}')
    finally:
        if b: b.close()
        wall.close()
        for s in (srv, other): s.shutdown(); s.server_close()


def tester_page_pass(browser, url, out, problems, store):
    """1.322.0: a project's Tools, App tester (static/js/app-tester.js): off, on with what it found, the settings, a run that goes on. As lines_pass."""
    from hubstore import app_tester as at
    p = store.create_project('App tester check', 'For the layout check')['id']; store.patch_files(p, 0, 'Files', [{'path': 'compose.yaml', 'content': 'services: {web: {image: app}}'}]); now = time.time()
    def rows(state):
        with store.connect() as c:
            for t in ('at_settings', 'at_runs', 'at_finds'): c.execute(f'DELETE FROM {t} WHERE project=?', (p,))
            if not state: return
            c.execute("INSERT INTO at_settings(project,state,data,last_planned,at) VALUES(?,'on',?,?,?)", (p, json.dumps(dict(at._at_default(), schedule='daily 03:00', tz='UTC')), now, now)); d = json.dumps(dict(at._at_default(), label='Claude Code on a server with a rather long name (uses your plan)', priced=True, local=False))
            c.execute("INSERT INTO at_runs(id,project,how,revision,state,detail,data,steps,tokens,usd,diary,result,created,started,finished) VALUES('at_a',?,'now',1,'done','',?,31,412000,0.87,?,?,?,?,?)", (p, d, json.dumps(['I open the list and add a note', 'I press Clear all and look whether the notes are gone']), json.dumps(dict(unsure=['The search was slow once'], pages=6)), now - 4000, now - 3800, now - 3000))
            if state == 'going': c.execute("INSERT INTO at_runs(id,project,how,revision,state,data,steps,tokens,usd,diary,created,started,seen) VALUES('at_b',?,'now',1,'trying',?,4,60000,0.12,?,?,?,?)", (p, d, json.dumps(['I try the form with a very long input: ' + 'x' * 120]), now - 200, now - 100, now))
            for i, (title, st) in enumerate((('Clear all says that it cleared and clears nothing', 'listed'), ('GET /reports/aVeryLongAddressWithoutAnyPlaceToBreakItAnywhere/' + 'x' * 60 + ' answered 500', 'listed'), ('A button without a name', 'no_fault'))):
                c.execute("INSERT INTO at_finds(id,project,run,kind,mark,title,route,data,state,first_rev,last_rev,last_run,first,last) VALUES(?,?,'at_a','tried','x',?,'/',?,?,1,1,'at_a',?,?)", (f'af_{i}', p, title, json.dumps(dict(title=title, happened='It says "All notes are cleared", and the three notes are still in the list.', tried='Pressed Clear all with three notes in the list', expected='An empty list', page='/notes?sort=' + 'y' * 80, route='/', width='phone', weight='wrong', steps=['Open /', 'Click button "Clear all"'], back=False)), st, now - 3500, now - 3500))
    for width, scheme in ((1400, 'dark'), (980, 'light'), (390, 'dark'), (390, 'light')):
        ctx = browser.new_context(viewport={'width': width, 'height': 860}, color_scheme=scheme, has_touch=width == 390); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} app tester'
        page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
        def look(where):
            checked[0] += 1; page.wait_for_timeout(350); page.screenshot(path=str(out / f'{width}-{scheme}-app-tester-{where}.png'))
            for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: problems.append(f'{tag} {where}: {x}')
            errors.clear(); saw = page.evaluate("""() => { const d = document.querySelector('#ptool-dialog'), r = d.getBoundingClientRect(), b = document.getElementById('ptool-body'); return {box: [r.left, r.top, r.width, r.height].map(Math.round), sideways: [d, b].map(n => n.scrollWidth - n.clientWidth),
              out: [...d.querySelectorAll('*')].filter(n => n.getClientRects().length && n.getBoundingClientRect().right > r.right + 1).slice(0, 5).map(n => n.tagName + '.' + n.className), text: b.innerText.replace(/\\s+/g, ' ').slice(0, 260)}; }""")
            arranged.append(f'{tag} {where}: {saw}'); 
            if saw['out'] or max(saw['sideways']) > 1: arranged.append(f'{tag} {where}: NOT AS EXPECTED: something sticks out')
        try:
            rows(''); page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate('p => openProject(p)', p); page.wait_for_load_state('networkidle'); page.evaluate("ptOpen('tester')"); page.wait_for_selector('#ptool-body p.banner'); look('off'); page.evaluate("shut(document.getElementById('ptool-dialog'))"); page.wait_for_timeout(300)
            for state in ('on', 'going'):
                rows(state); page.evaluate("ptOpen('tester')"); page.wait_for_selector('#ptool-body .at-find'); look(state)
                page.evaluate("document.querySelectorAll('#ptool-body details').forEach(d => { d.open = true; })"); look(state + '-open'); page.evaluate("(b => { b.scrollTop = b.scrollHeight; })(document.getElementById('ptool-body'))"); look(state + '-settings'); page.evaluate("shut(document.getElementById('ptool-dialog'))"); page.wait_for_timeout(300)
        except Exception as e:
            arranged.append(f'{tag}: this pass stopped early ({type(e).__name__}: {why(e)})')
        finally:
            for x in errors: problems.append(f'{tag}: {x}')
            ctx.close()
    rows('')


def break_in_pass(browser, url, out, store):
    """1.325.0: a project's Tools, Break-in test (static/js/break-in.js): off, on with holes in every state and one opened, the settings, a test under way. What does not fit
    is told in advisory lines, each by its name."""
    from hubstore import break_in as bi
    p = store.create_project('Break-in check', 'For the layout check')['id']; store.patch_files(p, 0, 'Files', [{'path': 'compose.yaml', 'content': 'services: {web: {image: app}}'}]); now = time.time(); long = 'averyveryverylongunbrokenword' * 4
    real, bi._bi_writers = bi._bi_writers, lambda c, pid, at: [(dict(id='w', computer='pc-x', device='pc-x', name='Server', agent='claude', model='', local=False, label='Claude Code on ' + long), ''), (dict(id='v', computer='pc-y', device='pc-y', name='Laptop', agent='claude', model='', local=False, label='Claude Code on Laptop'), 'needs a newer client there')]
    run_sql = "INSERT INTO bi_runs(id,project,revision,kind,device,state,why,doing,writer,usd,used,minutes,turns,requests,found,data,by_name,created,started,heard,finished) VALUES(?,?,1,?,'pc-x',?,?,?,'{\"agent\":\"claude\",\"label\":\"Claude Code on Server\"}',2,0.84,30,6,120,2,?,'',?,?,?,?)"
    data = json.dumps(dict(doubts=['No limit on sign-ins ' + long], left_out=['web: privileged'], out=dict(names=[['news.' + long, 2]], blocked=1), sealed=dict(containers=2, places=7, network='ipvlan'), still_there=[], checked=None))

    def rows(state):
        with store.connect() as c:
            for t in ('bi_projects', 'bi_runs', 'bi_holes'): c.execute(f'DELETE FROM {t} WHERE project=?', (p,))
            if not state: return
            c.execute("INSERT INTO bi_projects(project,computer,agent,model,usd,minutes,by_name,at) VALUES(?,'pc-x','claude','',2,30,'',?)", (p, now))
            c.execute(run_sql, ('bir_a', p, 'test', 'done', '', '', data, now - 900, now - 890, now, now))
            if state == 'under way': c.execute(run_sql, ('bir_b', p, 'test', 'running', '', 'Turn 3: thinking', '{}', now, now, now, None))
            for i, (st, sev) in enumerate((('new', 'high'), ('new', 'low'), ('fixed', 'medium'), ('ignored', 'low'))):
                c.execute("INSERT INTO bi_holes(id,project,kind,route,file,line,code,severity,title,what,fix,note,answer,proof,state,first_rev,last_rev,gone_rev,created,last) VALUES(?,?,'runs',?,'app/routes/orders.py',41,?,?,?,?,?,?,?,?,?,1,1,1,?,?)",
                          (f'bih_{i}', p, 'GET /orders/' + long, 'row = ' + long, sev, 'Anybody can read every order ' + long, 'What is wrong. ' * 12 + long, 'Compare the owner.\n' + long, 'Only you can say whether that is meant.', '{"id": 1, "x": "' + long + '"}',
                           json.dumps(dict(kind='runs', step=1, steps=[dict(to='web:8000', path='/orders/1?q=' + long)])), st, now, now))
    try:
        for width in (390, 980, 1400):
            for scheme in ('dark', 'light'):
                ctx = browser.new_context(viewport={'width': width, 'height': 860}, color_scheme=scheme, has_touch=width == 390); page = ctx.new_page(); page.set_default_timeout(10000); errors = []; tag = f'{width}px {scheme} break-in test'
                page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))

                def look(where):
                    checked[0] += 1; page.wait_for_timeout(300); page.screenshot(path=str(out / f'{width}-{scheme}-break-in-{where.replace(" ", "-")}.png'))
                    for x in page.evaluate(PROBE, [MIN_CONTROL, ROWS]) + errors: arranged.append(f'{tag} {where}: {x}')
                    errors.clear()
                try:
                    rows(''); page.goto(url); page.wait_for_load_state('networkidle'); page.evaluate('p => openProject(p)', p); page.wait_for_load_state('networkidle')
                    page.evaluate("ptOpen('breakin')"); page.wait_for_selector('#ptool-body .break-in-form'); look('off')
                    rows('on'); page.evaluate("ptOpen('breakin')"); page.wait_for_selector('#ptool-body .break-in-hole'); look('holes')
                    page.evaluate("for (const d of document.querySelectorAll('#ptool-body details')) d.open = true"); page.wait_for_selector('#ptool-body .break-in-code'); page.wait_for_selector('#ptool-body .break-in-form'); look('opened')
                    rows('under way'); page.evaluate("ptOpen('breakin')"); page.wait_for_selector('#ptool-body .break-in-now'); look('under way')
                    arranged.append(f'{tag}: seen in every state')
                except Exception as e: arranged.append(f'{tag}: {type(e).__name__}: {str(e)[:300]}')
                finally: ctx.close()
    finally: bi._bi_writers = real; rows('')


BUDGET = 780   # seconds for the whole check: the deploy stops it at 900 and then nothing goes live


# What runs side by side: each part has a hub and a browser of its own, so no pass sees what another part left behind. The first four must finish.
MUST = ('views-2560', 'views-1400', 'views-390', 'base')
PARTS = MUST + ('quick', 'canvas', 'days', 'files', 'find', 'waits', 'read', 'write', 'tester')


def passes(part, browser, url, out, problems, store):
    """The passes of one part after the views, each as (name, call). The names are what the report says when one stops."""
    b, u, o, p, s = browser, url, out, problems, store
    def tablet_too():
        try: tablet['notes'], tablet['views'] = tablet_pass(b, u, o)   # advisory: never part of problems
        except Exception as e: tablet['notes'], tablet['views'] = [f'the pass did not run ({type(e).__name__})'], 0
    return {
        'base': [('glass', lambda: glass_pass(b, u, o, p)), ('home', lambda: home_pass(b, u, o, p)), ('tablet', tablet_too), ('arrange', lambda: arrange_pass(b, u, o, p)), ('explorer', lambda: explorer_pass(b, u, o, p)),
                 ('board drag', lambda: board_drag_pass(b, u, o, arranged)), ('widgets', lambda: widgets_pass(b, u, o)), ('talk', lambda: talk_pass(b, u, o))],   # board drag: printed, never part of problems
        'quick': [('quick notes', lambda: notes_pass(b, u, o, p)), ('lines', lambda: lines_pass(b, u, o, p, s)), ('first plan', lambda: first_plan_pass(b, u, o, p, s)), ('bring work', lambda: bring_work_pass(b, u, o, p, s))],   # 1.292.0, 1.293.0
        'canvas': [('canvas', lambda: canvas_pass(b, u, o, p)), ('groups', lambda: groups_pass(b, u, o, p))],   # 1.294.0, 1.295.0
        'days': [('days', lambda: days_pass(b, u, o, p)), ('pages online', lambda: online_pass(b, u, o, p)), ('write it up', lambda: write_up_pass(b, u, o, p, s)), ('project lead', lambda: lead_pass(b, u, o, p, s)), ('file link', lambda: file_link_pass(b, u, o, p, s))],   # 1.296.0 to 1.298.0
        'files': [('files', lambda: files_pass(b, u, o, p, s)), ('plugin screens', lambda: plugins_pass(b, u, o, p, s)), ('own plugins', lambda: own_plugins_pass(b, u, o, s))],   # 1.299.0, 1.310.0
        'find': [('find', lambda: find_pass(b, u, o, p, s))],   # 1.300.0
        'waits': [('one after another', lambda: waits_pass(b, u, o, p, s)), ('side by side', lambda: beside_pass(b, u, o, p, s))],   # 1.301.0, 1.321.0
        'read': [('easier to read', lambda: read_pass(b, u, o, p, s)), ('diagrams', lambda: diagrams_pass(b, u, o, p, s)), ('experiments', lambda: experiments_pass(b, u, o, p, s))],   # 1.302.0, 1.303.0
        'write': [('editor tools', lambda: editor_tools_pass(b, u, o, p, s)), ('type once', lambda: type_once_pass(b, u, o, p, s))],   # 1.304.0, 1.305.0
        'tester': [('the app tester, its browser', lambda: tester_drive_pass(b, u, o)), ('the app tester, its page', lambda: tester_page_pass(b, u, o, p, s)), ('break-in test', lambda: break_in_pass(b, u, o, s))],   # 1.322.0
    }.get(part, [])


def run(out, chromium, part, keep=lambda problems: None):
    """One part, in this process. keep() is called after each pass, so what was seen is there also when the part is stopped."""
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
            for width in WIDTHS if part.startswith('views-') else ():
                if part != f'views-{width}': continue
                for scheme in SCHEMES:
                    page = browser.new_page(viewport={'width': width, 'height': 900}, color_scheme=scheme)
                    errors = []
                    page.on('pageerror', lambda e: errors.append('script error: ' + str(e)))
                    page.on('console', lambda m: errors.append('console: ' + m.text) if m.type == 'error' and not m.text.startswith('Failed to load resource') else None)
                    page.on('response', lambda r: errors.append(f'HTTP {r.status} for {r.url}') if r.status >= 400 and not r.url.endswith('/favicon.ico') else None)
                    page.on('dialog', lambda d: d.dismiss())
                    page.goto(url); page.wait_for_load_state('networkidle')
                    page.evaluate(MENU_OPEN)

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
                            page.evaluate("id => document.getElementById(id).click()", f'{bar}-{key}'); page.wait_for_load_state('networkidle'); check(f'{where}-{key}')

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
                    page.wait_for_selector('#weekly-digest', state='attached'); page.evaluate("document.getElementById('weekly-digest').open=true")   # 1.287.0: a part that opens
                    page.wait_for_selector('#weekly-digest-past'); page.evaluate("statusAllFigures||document.getElementById('status-all').click()"); check('status-all')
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
                    # 1.289.0: panels that open (static/js/part-folds.js): as they stand first, then every page with all of them open
                    page.evaluate("document.getElementById('settings-tabs-infrastructure').click()"); page.wait_for_load_state('networkidle'); check('settings-infrastructure-closed')
                    page.evaluate("document.getElementById('settings-tabs-general').click()"); page.evaluate('pfAll(true)'); page.wait_for_load_state('networkidle'); check('settings-general-open')
                    subtabs('settings-tabs', 'settings')
                    # 1.115.0: each long Settings tab's parts (its submenu), every part after the first checked on its own.
                    for tab in page.eval_on_selector_all('#settings-tabs [role=tab]', 'bs => bs.filter(b => !b.hidden).map(b => b.dataset.tab)'):
                        if not page.query_selector(f'#settings-sub-{tab}'): continue
                        page.evaluate("id => document.getElementById(id).click()", f'settings-tabs-{tab}');   # on a phone the menu is folded (1.286.0)
                        page.wait_for_load_state('networkidle')
                        subtabs(f'settings-sub-{tab}', f'settings-{tab}')
                    # 1.80.0: the weekly memory check's past checks, from its button on Settings, Skills and memories.
                    page.evaluate("document.getElementById('settings-tabs-skills').click()"); page.wait_for_selector('#memory-check-past')
                    popup('memory-check', 'settings-popup-memory-check', '#memory-check-past')
                    page.click('#projects-tab', force=True); page.wait_for_load_state('networkidle')
                    page.click('.card >> nth=0'); page.wait_for_load_state('networkidle')
                    for tab in DETAIL_TABS:
                        folds = tab in ('overview', 'settings')
                        page.evaluate(f'pfAll({str(folds).lower()})'); page.click(f'#tab-{tab}'); page.wait_for_load_state('networkidle'); check('project-' + tab)
                        if folds: page.evaluate('pfAll(false)'); check(f'project-{tab}-closed')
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
            for name, go in passes(part, browser, url, out, problems, store):
                began = time.monotonic()
                try: go()
                except Exception as e:
                    if part in MUST: raise
                    arranged.append(f'{name}: the pass stopped ({type(e).__name__}: {str(e)[:200]})')
                arranged.append(f'{name}: {time.monotonic() - began:.0f} s'); keep(problems)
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


def one_part(out, chromium, part):
    """What a child process does: run one part and leave what it saw in part-NAME.json (rewritten after each pass)."""
    parent = os.getppid()
    def alone():   # the check itself was stopped: end too, so that no browser stays behind
        while True:
            time.sleep(2)
            if os.getppid() != parent: os._exit(3)
    threading.Thread(target=alone, daemon=True).start()
    began = time.monotonic(); file = out / f'part-{part}.json'

    def keep(problems, done=False, crashed=''):
        tmp = file.with_suffix('.tmp')
        tmp.write_text(json.dumps({'problems': problems, 'arranged': arranged, 'tablet': tablet, 'views': checked[0], 'seconds': round(time.monotonic() - began), 'done': done, 'crashed': crashed}, default=str), encoding='utf-8')
        os.replace(tmp, file)
    try: keep(run(out, chromium, part, keep), done=True)
    except Exception as e:
        import traceback
        if 'Executable doesn' in str(e) or 'executable' in str(e).lower() and 'chromium' in str(e).lower(): return 2
        keep([], crashed=traceback.format_exc()); return 1
    return 0


def side_by_side(out, given, names=PARTS, budget=BUDGET, command=None):
    """Run the parts, a few at a time, and put what they saw together: {'problems', 'arranged', 'tablet', 'views', 'crashed', 'none'}."""
    command = command or (lambda n: [sys.executable, str(Path(__file__).resolve()), '--part', n, '--out', str(out), *(['--chromium', given] if given else [])])
    most = max(2, min(5, (os.cpu_count() or 2) - 1)); began = time.monotonic(); waiting = list(names); going = {}; ended = {}
    def stop(p):
        try: os.killpg(p.pid, signal.SIGKILL)
        except (OSError, AttributeError): p.kill()
        p.wait()
    for n in names: (out / f'part-{n}.json').unlink(missing_ok=True)
    try:
        while (waiting or going) and time.monotonic() - began < budget and 2 not in ended.values():
            while waiting and len(going) < most:
                n = waiting.pop(0)
                with open(out / f'part-{n}.log', 'wb') as log: going[n] = subprocess.Popen(command(n), stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
            for n, p in list(going.items()):
                if p.poll() is not None: ended[n] = p.returncode; del going[n]
            time.sleep(0.2)
    finally:
        for p in going.values(): stop(p)
    all_ = {'problems': [], 'arranged': [], 'tablet': {'notes': [], 'views': 0}, 'views': 0, 'crashed': '', 'none': 2 in ended.values()}
    for n in names:
        try: got = json.loads((out / f'part-{n}.json').read_text(encoding='utf-8'))
        except (OSError, ValueError): got = {}
        all_['problems'] += got.get('problems') or []; all_['arranged'] += got.get('arranged') or []; all_['views'] += got.get('views') or 0
        if n == 'base' and got.get('tablet'): all_['tablet'] = got['tablet']
        if got.get('done'): all_['arranged'].append(f'part {n}: {got["seconds"]} s, {got["views"]} views'); continue
        if n in ended:
            try: said = got.get('crashed') or (out / f'part-{n}.log').read_text(encoding='utf-8', errors='replace')[-3000:]
            except OSError: said = ''
            why = f'part {n} ended with {ended[n]}'
        else: said, why = '', f'part {n} ' + ('was not finished' if n in going else 'was not reached') + f' after {budget} s'
        if n in MUST: all_['crashed'] += f'{why}\n{said}\n'
        else: all_['arranged'].append(f'{why}: the pass stopped. {" ".join(said.split())[-300:]}')
    return all_


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--out', type=Path, help='folder for the screenshots (default: a new temporary folder)')
    ap.add_argument('--chromium', help='Chromium executable (default: AIHUB_CHROMIUM, chromium on PATH, else Playwright\'s own)')
    ap.add_argument('--part', choices=PARTS, help='run this part alone, in this process')
    a = ap.parse_args()
    try:
        import playwright, uvicorn  # noqa: F401
    except ImportError as e:
        print(f'Portal layout check cannot run here: {e.name} is not installed (pip install playwright uvicorn)'); return 2
    out = (a.out or Path(tempfile.mkdtemp(prefix='aihub-layout-shots-'))).resolve(); out.mkdir(parents=True, exist_ok=True)
    if a.part: return one_part(out, find_chromium(a.chromium), a.part)
    got = side_by_side(out, a.chromium)
    if got['none']: print('Portal layout check cannot run here: no Chromium (install one, or run: playwright install chromium)'); return 2
    for n in got['arranged']: print('advisory (arrange): ' + n[:420], flush=True)
    tablet.update(got['tablet'])
    advise(out)   # the tablet pass's notes first, so the result below stays the last thing printed (callers may keep only the end)
    if got['crashed']:
        print('Portal layout check CRASHED'); report(out, 'Portal layout check CRASHED:', got['crashed'].splitlines() + got['problems']); return 1
    problems, views = got['problems'], got['views']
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
