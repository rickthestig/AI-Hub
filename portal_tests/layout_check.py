#!/usr/bin/env python3
"""Portal layout check: start a disposable hub with sample data, open every view in headless Chromium and fail on what tests cannot see.

Checked at 2560 px (wide), 1400 px and 390 px, in dark and light: page and console errors, failed requests, sideways scrolling, form controls squeezed below a
usable width or pushed off screen, and overlapping controls in a row. Every tab is opened: a view's own tabs (Connect devices, Skills), the Settings page's
tabs and a project's tabs. Screenshots of every view go to --out (default: a temporary folder).

Needs the hub's requirements plus Playwright (`pip install playwright`) and a Chromium: either Playwright's own (`playwright install chromium`)
or a system one (found on PATH, or given with --chromium / AIHUB_CHROMIUM). Exit status 0 = passed, 1 = layout problems, 2 = cannot run here.
Run from anywhere: it changes to the repository root. Nothing outside its temporary folders is touched.
"""
import argparse, hashlib, json, os, shutil, socket, sys, tempfile, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIDTHS = (2560, 1400, 390)
SCHEMES = ('dark', 'light')
VIEWS = ('projects', 'connections', 'skills', 'memories', 'status')
DETAIL_TABS = ('overview', 'files', 'history', 'storage', 'handoff', 'settings')
ROWS = '.search-row, .update-row, .actions, .row-actions, .panel-heading, .field-pair, .project-actions'
MIN_CONTROL = 40  # px: narrower than this an input or select cannot show its text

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
    os.environ.update(AI_DATA=str(tmp / 'data'), WEB_TOKEN_FILE=str(tmp / 'web-token'), PUBLIC_ORIGIN=f'http://127.0.0.1:{port}', AI_BACKGROUND='0')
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
    for label, host, version in (('Laptop client', 'laptop', 'aihub-1.0'), ('Server client', 'server', server.client_version() or 'aihub-1.0')):
        t = store.tokens_create(label); fp = hashlib.sha256(host.encode()).hexdigest()
        store.token_auth(t['token'], fp)
        store.device_enroll(t['id'], {'hostname': host, 'client': version, 'agents': 'claude:terminal,codex:desktop'})
        # Agents now: one row per state, with a long unbroken task, so both panels (Projects and Connect devices) are laid out.
        for agent, state, session in (('claude', 'working', 'a1'), ('codex', 'asking', 'a2'), ('opencode', 'stopped', 'a3')):
            if getattr(store, 'agent_status_report', None):
                store.agent_status_report(t['id'], agent, state, session + host, p, 'layout-check-folder-with-a-long-name',
                                          'Make the sample page look right at every width ' + 'averyveryverylongunbrokenword' * 4)
    # Scratchpad (hub 1.31.0): an open intent on a line range and an open question, so the project's Scratchpad panel has rows.
    if getattr(store, 'scratchpad_post', None):
        store.scratchpad_post(p, 'intent', 'Reworking the greeting so every width shows ' + 'averyveryverylongunbrokenword' * 3,
                              paths=[{'path': 'src/app.py', 'start_line': 1, 'end_line': 2}, 'scripts/'], session='a1laptop', agent='claude')
        store.scratchpad_post(p, 'question', 'Is anyone else changing README.md this afternoon?', session='a2server', agent='codex')
    store.handoff_create('web', p, '', 'Continue the layout work', '')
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
    return p


checked = [0]  # views laid out and checked, counted as run() opens them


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
                    # The Settings page: from the phone's section list, or the sidebar's Settings menu.
                    if page.is_visible('#settings-tab'): page.click('#settings-tab')
                    else: page.click('#settings-toggle'); page.click('#settings-all')
                    page.wait_for_load_state('networkidle'); check('settings')
                    subtabs('settings-tabs', 'settings')
                    page.click('#projects-tab', force=True); page.wait_for_load_state('networkidle')
                    page.click('.card >> nth=0'); page.wait_for_load_state('networkidle')
                    for tab in DETAIL_TABS:
                        page.click(f'#tab-{tab}'); page.wait_for_load_state('networkidle'); check('project-' + tab)
                    page.close()
            browser.close()
    finally:
        srv.should_exit = True
        shutil.rmtree(tmp, ignore_errors=True)
    return problems


def report(out, head, lines):
    """Keep the result where a deploy can still find it: problems.txt next to the screenshots, and the start of it on stderr, because
    callers may keep only the end of the output (the the home server deploy's task result keeps its last 8000 characters)."""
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
