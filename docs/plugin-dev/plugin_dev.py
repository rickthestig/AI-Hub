#!/usr/bin/env python3
"""Make, check, try and pack an AI Hub plugin with screens, on your own computer (docs/plugin-api.md). Python 3.9 or newer, nothing to install.

  plugin_dev.py new FOLDER [--id ID] [--name NAME]     a copy of the starter plugin (docs/plugin-starter), with an id and a name of its own
  plugin_dev.py check FOLDER                           what the hub would refuse, what will not work in the locked frame, and what is worth a look
  plugin_dev.py serve FOLDER [--project DIR]           try it in your browser, with a stand-in for the hub that keeps everything in memory
  plugin_dev.py zip FOLDER [OUT]                       the ZIP to upload or to attach to a GitHub release (OUT: beside FOLDER, <id>.zip)

It writes to FOLDER (new) and OUT (zip), nowhere else, and calls no other computer. serve answers on 127.0.0.1 alone. It shows a screen with the hub's own page around
it (static/js/plugin-host.js), so it needs a copy of the hub: the one this file came with, or --hub-files FOLDER. Files a part of plugin.json would bring go into
FOLDER/.parts while you try it; names that begin with a dot are never packed."""
import argparse, base64, binascii, fnmatch, hashlib, html, json, os, re, sys, threading, time, zipfile, zlib
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
# ---- the hub's own limits: hubstore/plugin_app.py, plugins.py, plugin_store.py, plugin_calls.py, board.py. hub_tests/plugin_starter_cases.py holds them equal. ----
MIB = 1024 * 1024
PA_API = 1; PA_SCREENS = 4; PA_OPENS = 8; PA_PATTERNS = 20; PA_COLLECTIONS = 12; PA_SITES = 5; PA_PARTS = 4
PA_FILES_MAX = 400; PA_ZIP_MAX = 8 * MIB; PA_UNPACKED_MAX = 24 * MIB; PA_FILE_MAX = 8 * MIB
PA_PART_HOSTS = ('registry.npmjs.org', 'github.com')
PA_TYPES = ('html js mjs css json map svg png jpg jpeg gif webp avif ico woff woff2 ttf otf wasm txt md csv bcmap pfb icc mp3').split()
PL_MANIFEST_MAX = 256 * 1024; PL_NAME_MAX = 80; PL_TEXT_MAX = 300; PL_INSTR_MAX = 6000; PL_MAX = 10
PX_VALUE_MAX = PX_TEXT_MAX = 256 * 1024; PX_TITLE_MAX = 300; PX_ITEMS_MAX = 100000; PX_MB = 50; PX_BATCH = 200; PX_PAGE = 500
PC_TEXT_MAX = PC_PIECE = 2 * MIB; PC_SAVE_FILES = 50; PC_SAVE_BYTES = 40 * MIB; PC_ASK_TITLE = 200; PC_ASK_HEAD = 300; DETAIL_MAX = 8000
PL_KEYS = 'format id name version description author homepage hub source default widgets agents jobs computer collect app'.split()
APP_KEYS = 'api screens opens files data board previews sites parts code guide'.split()
ITEM_KEYS = 'about id under fields title text unique typed stamp first resets people'.split()
KINDS = 'text number yes list names file'.split()
MIME = dict(html='text/html; charset=utf-8', js='text/javascript; charset=utf-8', mjs='text/javascript; charset=utf-8', css='text/css; charset=utf-8', json='application/json', map='application/json',
            svg='image/svg+xml', png='image/png', jpg='image/jpeg', jpeg='image/jpeg', gif='image/gif', webp='image/webp', avif='image/avif', ico='image/x-icon', woff='font/woff', woff2='font/woff2',
            ttf='font/ttf', otf='font/otf', wasm='application/wasm', mp3='audio/mpeg', txt='text/plain; charset=utf-8', md='text/plain; charset=utf-8', csv='text/plain; charset=utf-8')
KEY = re.compile(r'[a-z0-9][a-z0-9-]{0,23}'); NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}'); PLUGIN_ID = re.compile(r'[a-z0-9][a-z0-9-]{1,31}'); VERSION = r'\d{1,6}(?:\.\d{1,6}){1,3}'
PART = r'[^,\\*?\[\]\x00-\x1f/]{1,100}'
PATTERN = re.compile(rf'\*|\*\.[A-Za-z0-9]{{1,12}}|(?:{PART}/){{1,8}}(?:\*\.[A-Za-z0-9]{{1,12}})?|(?:{PART}/){{0,8}}{PART}')
HOST = re.compile(r'(?=.{4,120}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+')


def ending(path): return path.rsplit('.', 1)[-1].lower() if '.' in path.rsplit('/', 1)[-1] else ''
def good_path(p): return isinstance(p, str) and 0 < len(p) <= 200 and all(NAME.fullmatch(x) for x in p.split('/'))
def matches(patterns, path):
    """Whether a project file's path is one that patterns of plugin.json name."""
    for p in patterns:
        folder, _, end = p.rpartition('/*')
        if p in ('*', path) or p.startswith('*.') and path.lower().endswith(p[1:].lower()) or p.endswith('/') and path.startswith(p): return True
        if '/*.' in p and path.startswith(folder + '/') and path.lower().endswith(end.lower()): return True
    return False


# ---- check: the hub's own checks ---------------------------------------------------------------------------------------------------------------------
def manifest_problems(m):
    """What the hub refuses in a plugin.json: every problem, where the hub names the first."""
    out = []; say = out.append
    def only(d, what, keys):
        if not isinstance(d, dict): say(f'{what} is an object.'); return {}
        for k in sorted(set(d) - set(keys)): say(f'{what} has an unknown setting: {str(k)[:40]}.')
        return d
    def words(v, what, most, need=True, lines=False):
        v = '' if v is None else v
        if not isinstance(v, str): return say(f'{what} is text.')
        if need and not v.strip(): say(f'{what} is missing.')
        if len(v if lines else ' '.join(v.split())) > most: say(f'{what} is longer than {most} characters.')
    def many(v, what, most, least=0):
        if v is None: v = []
        if not isinstance(v, list) or not least <= len(v) <= most: say(f'{what} is a list of {least} to {most}.'); return []
        return v
    def keyed(rows, what, field='key'):
        seen = set()
        for r in rows:
            k = r.get(field) if isinstance(r, dict) else None
            if not isinstance(k, str) or not KEY.fullmatch(k) or k in seen: say(f'{what}: each has a {field} of its own, lowercase letters, digits and dashes, up to 24.')
            else: seen.add(k)
    m = only(m, 'plugin.json', PL_KEYS)
    if m.get('format', 1) != 1: say('format is 1.')
    if not isinstance(m.get('id'), str) or not PLUGIN_ID.fullmatch(m['id']): say('id is 2 to 32 lowercase letters, digits and dashes.')
    if not isinstance(m.get('version'), str) or not re.fullmatch(VERSION, m['version']): say('version looks like 1.0 or 1.2.3.')
    words(m.get('name'), 'name', PL_NAME_MAX); words(m.get('description'), 'description', PL_TEXT_MAX, False); words(m.get('author'), 'author', PL_NAME_MAX, False)
    if m.get('hub') and (not isinstance(m['hub'], str) or not re.fullmatch(r'>=\s*' + VERSION, m['hub'])): say('hub names the oldest hub it runs on, such as ">=1.310.0".')
    if m.get('homepage') and (not isinstance(m['homepage'], str) or not re.fullmatch(r'https://[^\s@]{1,292}', m['homepage'])): say('homepage is an https:// address.')
    src = only(m.get('source') or {}, 'source', ['github']).get('github')
    if src and (not isinstance(src, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}', src)): say('source.github is owner/repository.')
    if m.get('computer') is not None: say('Only plugins that come with the hub put files on computers (computer).')
    for k in ('widgets', 'agents', 'jobs'): keyed(many(m.get(k), k, PL_MAX), k)
    for a in m.get('agents') or [] if isinstance(m.get('agents'), list) else []:
        a = only(a, 'An agent', ['key', 'name', 'description', 'instructions'])
        words(a.get('name'), 'An agent\'s name', PL_NAME_MAX); words(a.get('description'), 'An agent\'s description', PL_TEXT_MAX, False); words(a.get('instructions'), 'An agent\'s instructions', PL_INSTR_MAX, lines=True)
    if m.get('app') is None:
        if not any(m.get(k) for k in ('widgets', 'agents', 'jobs', 'collect')): say('The plugin brings nothing: no screens (app), widgets, agents or jobs.')
        return out
    a = only(m['app'], 'app', APP_KEYS); screens = many(a.get('screens'), 'app.screens', PA_SCREENS, 1)
    if a.get('api', 1) != PA_API: say(f'app.api is {PA_API}.')
    keyed(screens, 'app.screens')
    for s in screens:
        s = only(s, 'A screen', ['key', 'title', 'where', 'entry']); words(s.get('title'), 'A screen\'s title', 40); entry = s.get('entry') or 'index.html'
        if s.get('where', 'project') not in ('project', 'hub'): say('A screen\'s where is project or hub.')
        if not good_path(entry) or not entry.endswith('.html'): say('A screen\'s entry is an .html file of the plugin.')
    for o in many(a.get('opens'), 'app.opens', PA_OPENS):
        o = only(o, 'An entry of opens', ['types', 'screen', 'label']); words(o.get('label'), 'A label of opens', 40)
        if any(not re.fullmatch(r'[a-z0-9]{1,12}', str(t).lower()) for t in many(o.get('types'), 'types', 12, 1)): say('types of opens are file endings without the dot, such as pdf.')
        if not any(isinstance(s, dict) and s.get('key') == o.get('screen') and s.get('where', 'project') == 'project' for s in screens): say('opens names one of the plugin\'s project screens.')
    files = only(a.get('files') or {}, 'app.files', ['read', 'write'])
    for k in ('read', 'write'):
        for p in many(files.get(k), 'app.files.' + k, PA_PATTERNS):
            if not isinstance(p, str) or not PATTERN.fullmatch(p) or any(x in ('.', '..') for x in p.split('/')): say(f'app.files.{k}: {str(p)[:60]} is none of *, *.ext, folder/, folder/*.ext or the path of one file.')
    data = many(a.get('data'), 'app.data', PA_COLLECTIONS); keyed(data, 'app.data', 'name')
    for d in data:
        d = only(d, 'A collection', ['name', 'agents', 'items']); shape = d.get('items')
        if d.get('agents', 'none') not in ('none', 'read', 'write'): say('agents of a collection is none, read or write.')
        if shape is not None:   # the hub looks closer: hubstore/plugin_shapes.py
            only(shape, 'items of a collection', ITEM_KEYS); fields = shape.get('fields') if isinstance(shape, dict) else None
            if not isinstance(fields, dict) or not 1 <= len(fields) <= 40 or any(not isinstance(f, dict) or f.get('kind') not in KINDS for f in fields.values()): say('items of a collection names 1 to 40 fields, each with a kind: ' + ', '.join(KINDS) + '.')
            for k in ('about', 'title', 'text'):
                if not isinstance(shape, dict) or not shape.get(k): say(f'items of a collection needs {k}.')
    if a.get('guide') is not None: words(a['guide'], 'app.guide', 4000)
    for k in ('board', 'previews'):
        if not isinstance(a.get(k, False), bool): say(f'app.{k} is true or false.')
    hosts = []
    for s in many(a.get('sites'), 'app.sites', PA_SITES):
        s = only(s, 'A site', ['host', 'why', 'optional']); h = s.get('host'); words(s.get('why'), 'Why it calls a site (why)', 300)
        if not isinstance(h, str) or not HOST.fullmatch(h) or re.fullmatch(r'[\d.]+', h) or h.rsplit('.', 1)[-1] in ('localhost', 'local', 'internal', 'lan', 'home') or h in hosts: say('A site is one public host name, each once, such as api.example.com.')
        if not isinstance(s.get('optional', False), bool): say('optional of a site is true or false.')
        hosts.append(h)
    parts = many(a.get('parts'), 'app.parts', PA_PARTS); keyed(parts, 'app.parts')
    for p in parts:
        p = only(p, 'A part', ['key', 'name', 'license', 'url', 'sha256', 'files']); words(p.get('name'), 'A part\'s name', 80); words(p.get('license'), 'A part\'s license', 60); url = p.get('url')
        u = urlsplit(url) if isinstance(url, str) and len(url) <= 400 and re.fullmatch(r'[!-~]+', url) else None
        if not u or u.scheme != 'https' or u.netloc not in PA_PART_HOSTS or u.query or u.fragment or not u.path.endswith(('.tgz', '.tar.gz', '.zip')) or u.netloc == 'github.com' and '/releases/download/' not in u.path:
            say('A part is a .tgz, .tar.gz or .zip at registry.npmjs.org, or a file of a GitHub release.')
        if not isinstance(p.get('sha256'), str) or not re.fullmatch(r'[0-9a-f]{64}', p['sha256']): say('A part has the SHA-256 of its file, in small letters.')
        give = p.get('files')
        if not isinstance(give, dict) or not 1 <= len(give) <= 60: say('A part names 1 to 60 files: {"where they go": "where they are in it"}.'); continue
        for to, frm in give.items():
            if not good_path(to[:-1] if to.endswith('/') else to) or to.split('/')[0] == '_hub' or not isinstance(frm, str) or len(frm) > 300 or frm.endswith('/') != to.endswith('/') or any(x in ('', '.', '..') for x in frm.rstrip('/').split('/')):
                say(f'A part: {str(to)[:60]} is no file name a plugin may use, or what it is taken from is no place in the part.')
    return out


def read_folder(folder):
    """(plugin.json or None, {path: file} of what is packed, problems)."""
    bad = []; files = {}; m = None
    try:
        raw = (folder / 'plugin.json').read_text(encoding='utf-8'); m = json.loads(raw)
        if len(raw) > PL_MANIFEST_MAX: bad.append(f'plugin.json is longer than {PL_MANIFEST_MAX} characters.')
    except OSError: bad.append('There is no plugin.json in this folder.')
    except ValueError as e: bad.append(f'plugin.json is not JSON: {e}.')
    total = 0
    for at, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith('.'))
        for n in sorted(names):
            f = Path(at) / n; path = f.relative_to(folder).as_posix()
            if n.startswith('.') or path == 'plugin.json': continue
            if f.is_symlink(): bad.append(f'{path} is a link, not a file.'); continue
            if not good_path(path): bad.append(f'{path}: a file name has letters, digits, dots, dashes and underscores only, and begins with a letter or digit.'); continue
            if path.split('/')[0] == '_hub': bad.append('_hub/ holds the hub\'s own files: use another folder name.'); continue
            if ending(path) not in PA_TYPES:
                if not n.upper().startswith(('LICENSE', 'NOTICE', 'COPYING')): bad.append(f'{path}: a plugin holds only files of these kinds: {", ".join(sorted(PA_TYPES))}.')
                continue
            size = f.stat().st_size; total += size; files[path] = f
            if size > PA_FILE_MAX: bad.append(f'{path} is larger than {PA_FILE_MAX // MIB} MiB.')
    if total > PA_UNPACKED_MAX: bad.append(f'The plugin is larger than {PA_UNPACKED_MAX // MIB} MiB unpacked.')
    if len(files) > PA_FILES_MAX: bad.append(f'A plugin holds up to {PA_FILES_MAX} files.')
    return m, files, bad


# ---- check: what the locked frame blocks, and what is worth a look. Helpful guesses of this tool, not checks of the hub. ---------------------------------
class Page(HTMLParser):
    """Reads one page of the plugin: scripts and handlers written into it, and what it loads."""
    def __init__(self): super().__init__(); self.bad = []; self.loads = []; self.script = None; self.sdk = False
    def handle_starttag(self, tag, attrs):
        a = {k: v or '' for k, v in attrs}
        for k in a:
            if k.startswith('on') and len(k) > 2: self.bad.append(f'<{tag} {k}=…> does nothing: scripts written into a page are blocked. Use addEventListener in a file of your own.')
        if tag in ('iframe', 'frame', 'object', 'embed'): self.bad.append(f'<{tag}> is blocked: a screen shows no page inside it.')
        if tag == 'base': self.bad.append('<base> is blocked.')
        if tag == 'form' and a.get('action'): self.bad.append('A form sends nothing to an address: handle its submit event and call preventDefault().')
        for k in ('src', 'href', 'poster'):
            if a.get(k) and not (tag == 'a' and k == 'href' and re.match(r'(https?:|#|mailto:)', a[k])): self.loads.append((tag, a[k]))
        if tag == 'script':
            self.script = '' if not a.get('src') and a.get('type', '') in ('', 'module', 'text/javascript', 'importmap') else None
            self.sdk = self.sdk or a.get('src') == '_hub/aihub.js'
    def handle_data(self, text):
        if self.script is not None: self.script += text
    def handle_endtag(self, tag):
        if tag == 'script' and self.script and self.script.strip(): self.bad.append('A script written into the page is blocked: put it into a file and load that with src.')
        if tag == 'script': self.script = None
LOOKS = ((r'\b(localStorage|sessionStorage|indexedDB|caches)\b', 'There is no storage in the locked frame ({}): keep things with hub.data.'), (r'\bdocument\.(cookie)\b', 'There are no cookies in the locked frame.'),
         (r'(?<![\w.$])(alert|confirm|prompt)\(', '{}() is blocked: use hub.ui.notice, hub.ui.confirm or hub.ui.ask.'), (r'\bwindow\.(open)\(', 'A screen opens no window: use hub.ui.openLink.'),
         (r'(?<![\w.$])(eval)\(|\bnew (Function)\(', 'eval and new Function are blocked. WebAssembly works.'), (r'\bnavigator\.(clipboard|serviceWorker)\b', 'navigator.{} is not there: hub.ui.copy copies a text.'),
         (r'''\bnew (Worker)\(\s*['"]''', 'A worker does not start from an address here: use hub.worker(path).'))


def page_problems(m, files):
    """(blocked, worth a look), each with the file it is in."""
    blocked = []; look = []; app = m.get('app') if isinstance(m, dict) and isinstance(m.get('app'), dict) else {}
    rows = lambda k: [x for x in app.get(k) or [] if isinstance(x, dict)] if isinstance(app.get(k) or [], list) else []
    hosts = [s.get('host') for s in rows('sites')]; given = [to for p in rows('parts') if isinstance(p.get('files'), dict) for to in p['files']]
    def loads(path, ref, what='loads'):
        ref = ref.strip()
        if re.match(r'(data:|blob:|#)', ref): return
        if re.match(r'[a-z][a-z0-9+.-]*:|//', ref, re.I): blocked.append(f'{path} {what} {ref[:80]}: nothing comes from another site. Put the file into the plugin, or name it as a part.'); return
        if ref.startswith('/'): blocked.append(f'{path} {what} {ref[:80]}: write addresses without a slash at the start, from the page\'s own folder.'); return
        at = os.path.normpath(os.path.join(os.path.dirname(path), unquote(ref.split('?')[0].split('#')[0]))).replace(os.sep, '/')
        if at not in files and at not in ('_hub/aihub.js', '_hub/aihub.css', '.') and not any(at == g or g.endswith('/') and at.startswith(g) for g in given): blocked.append(f'{path} {what} {ref[:80]}, which is not in the plugin.')
    for path, f in files.items():
        kind = ending(path)
        if kind not in ('html', 'css', 'js', 'mjs') or f.stat().st_size > PA_FILE_MAX: continue
        text = f.read_text(encoding='utf-8', errors='replace')
        if kind == 'html':
            page = Page(); page.feed(text); page.close()
            blocked += [f'{path}: {x}' for x in dict.fromkeys(page.bad)]
            for _, ref in page.loads: loads(path, ref)
            if any((s.get('entry') or 'index.html') == path for s in rows('screens')) and not page.sdk: look.append(f'{path} does not load _hub/aihub.js, so it cannot talk to the hub.')
        elif kind == 'css':
            for ref in re.findall(r'''url\(\s*['"]?([^'")]+)|@import\s+['"]([^'"]+)''', re.sub(r'/\*.*?\*/', '', text, flags=re.S)): loads(path, ref[0] or ref[1])
        elif '.min.' not in path:
            code = re.sub(r'(?m)^\s*//.*$', '', re.sub(r'/\*.*?\*/', '', text, flags=re.S))
            for pattern, said in LOOKS:
                hit = re.search(pattern, code)
                if hit: look.append(f'{path}: ' + said.format(next(g for g in hit.groups() if g)))
            for ref in re.findall(r'''(?m)(?:^|[;}\s])(?:import|export)\s*(?:[\w*${},\s]+\sfrom\s*)?['"]([^'"\n]+)['"]|\bimport\(\s*['"]([^'"\n]+)['"]\s*\)''', code):
                ref = ref[0] or ref[1]
                if re.match(r'\.{0,2}/|https?:', ref): loads(path, ref, 'imports')
                else: blocked.append(f'{path} imports {ref[:60]}: a name without ./ needs a build step or an import map, and the frame blocks import maps.')
            for host in dict.fromkeys(re.findall(r'''fetch\(\s*[`'"]https?://([^/`'"$]+)''', code)):
                if host not in hosts: blocked.append(f'{path} calls {host}, which app.sites of plugin.json does not name.')
    return blocked, look


def check(folder):
    """{'hub': what the hub refuses, 'frame': what the locked frame blocks, 'look': worth a look}."""
    m, files, bad = read_folder(folder); blocked = []; look = []
    if m is not None:
        bad += manifest_problems(m); app = m.get('app') if isinstance(m, dict) else None
        for s in (app.get('screens') or [] if isinstance(app, dict) and isinstance(app.get('screens') or [], list) else []):
            if isinstance(s, dict) and good_path(s.get('entry') or 'index.html') and (s.get('entry') or 'index.html') not in files: bad.append(f"The screen {str(s.get('title'))[:40]} starts with {s.get('entry') or 'index.html'}, which is not there.")
        for p in (app.get('parts') or [] if isinstance(app, dict) and isinstance(app.get('parts') or [], list) else []):
            for to in (p.get('files') if isinstance(p, dict) and isinstance(p.get('files'), dict) else {}):
                if to in files or to.endswith('/') and any(f.startswith(to) for f in files): bad.append(f'{to} is both in the folder and in a part.')
        blocked, look = page_problems(m, files)
        if isinstance(m, dict) and (m.get('widgets') or m.get('jobs') or m.get('collect')): look.append('Widgets, board jobs and data collectors are only looked at in outline here. Check in Settings, Plugins, Add a plugin reads them whole.')
    return dict(hub=list(dict.fromkeys(bad)), frame=blocked, look=look)


# ---- new and zip -----------------------------------------------------------------------------------------------------------------------------------------
def make_new(folder, id='', name='', starter=HERE.parent / 'plugin-starter'):
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())): raise SystemExit(f'{folder} is there already and not empty. Nothing was changed.')
    if not (starter / 'plugin.json').is_file(): raise SystemExit('The starter plugin is not beside this tool: keep docs/plugin-dev and docs/plugin-starter together.')
    id = id or re.sub(r'[^a-z0-9]+', '-', folder.resolve().name.lower()).strip('-')[:32].strip('-'); name = name or id.replace('-', ' ').capitalize()
    m = json.loads((starter / 'plugin.json').read_text(encoding='utf-8')); was = m['name']; m.update(id=id, name=name); bad = manifest_problems(m)
    if bad: raise SystemExit('\n'.join(bad))
    folder.mkdir(parents=True, exist_ok=True)
    for f in sorted(starter.iterdir()):
        if not f.is_file() or f.name.startswith('.'): continue
        text = f.read_text(encoding='utf-8')
        if f.name == 'plugin.json': text = re.sub(r'("id": )"[^"]*"', lambda x: x[1] + json.dumps(id), re.sub(r'("name": )"[^"]*"', lambda x: x[1] + json.dumps(name, ensure_ascii=False), text, count=1), count=1)
        elif f.suffix == '.html': text = text.replace(was, html.escape(name))
        (folder / f.name).write_text(text, encoding='utf-8')
    return id
def pack(folder, out=None):
    got = check(folder)
    if got['hub']: raise SystemExit('Not packed. The hub would refuse it:\n' + '\n'.join('- ' + x for x in got['hub']))
    m, files, _ = read_folder(folder); out = Path(out) if out else folder.resolve().parent / (m['id'] + '.zip')
    if folder.resolve() in out.resolve().parents: raise SystemExit('Put the ZIP outside of the plugin\'s folder, or the next one would hold it.')
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for path, f in [('plugin.json', folder / 'plugin.json'), *files.items()]: z.writestr(zipfile.ZipInfo(path, (1980, 1, 1, 0, 0, 0)), f.read_bytes(), zipfile.ZIP_DEFLATED)   # the same files give the same ZIP
    if out.stat().st_size > PA_ZIP_MAX: size = out.stat().st_size; out.unlink(); raise SystemExit(f'The ZIP would be {size / MIB:.1f} MiB. The hub takes up to {PA_ZIP_MAX // MIB} MiB: name large libraries as parts.')
    return out


# ---- serve: a stand-in for the hub -----------------------------------------------------------------------------------------------------------------------
class Refused(Exception):
    def __init__(self, code, text): super().__init__(text); self.code = code
def need(ok, code, text):
    if not ok: raise Refused(code, text)
whole = lambda v: isinstance(v, int) and not isinstance(v, bool)
SAMPLES = {'README.md': '# Sample project\n\nFiles that plugin_dev.py makes up. Give a folder of your own with --project.\n\n- [ ] Write the introduction\n- [x] Choose a name\n', 'notes/ideas.md': '# Ideas\n\n- A shorter first page\n- Pictures\n'}
SKIPPED = ('.*', 'node_modules', '__pycache__', '*.pem', '*.key', 'id_rsa', 'id_ed25519', 'credentials.json')
def picture():
    """A small PNG for the pretended task: a green field."""
    row = b'\0' + b'\x2e\x8b\x57' * 160; chunk = lambda k, d: len(d).to_bytes(4, 'big') + k + d + zlib.crc32(k + d).to_bytes(4, 'big')
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', (160).to_bytes(4, 'big') + (90).to_bytes(4, 'big') + b'\x08\x02\0\0\0') + chunk(b'IDAT', zlib.compress(row * 90)) + chunk(b'IEND', b'')


class Mock:
    """The hub's answers, close to hubstore/plugin_calls.py and plugin_store.py. The project's folder is only read; what a screen saves stays in memory."""
    STEPS = ((0, 'todo', 'Waiting'), (4, 'underway', 'Underway'), (10, 'done', 'Done'))
    def __init__(self, folder, project=None):
        self.folder = Path(folder); self.project = Path(project).resolve() if project else None; self.saved = {} if project else {k: v.encode() for k, v in SAMPLES.items()}
        self.revision = 1; self.items = {}; self.asks = {}; self.hashes = {}; self.lock = threading.RLock(); self.now = time.time; self.manifest()
    def manifest(self): self.m = json.loads((self.folder / 'plugin.json').read_text(encoding='utf-8')); self.app = self.m.get('app') or {}; return self.m
    def call(self, method, args=None, viewer=False, refuse='', project=True):
        with self.lock:
            try:
                f = self.METHODS.get(method); need(isinstance(args or {}, dict) and f, 'bad', f'This hub knows no call {str(method)[:40]}'); need(not refuse or method == 'hello', refuse, f'Refused because you chose it ({refuse}).')
                self.viewer = viewer; self.here = project
                try: return dict(ok=f(self, **(args or {})))
                except TypeError as e: raise Refused('bad', f'{method}: {str(e).split("() ")[-1][:120]}') if 'argument' in str(e) else e
            except Refused as e: return dict(refused=dict(code=e.code, error=str(e)))
    # -- rights
    def asked_for(self, part, what): need(part, 'not_approved', f"{self.m['name']} may not {what}: plugin.json does not ask for that")
    def change(self): need(not self.viewer, 'refused', 'A viewer cannot change this')
    def in_project(self): need(self.here, 'project', 'This screen belongs to no project')
    def patterns(self, k): self.in_project(); p = (self.app.get('files') or {}).get(k) or []; self.asked_for(p, k + ' files'); return p
    def room(self): return DETAIL_MAX - PC_ASK_HEAD - max([len(a['name']) + len(a['instructions']) for a in self.m.get('agents') or []] or [0])
    def hello(self):
        f = self.app.get('files') or {}; w = not self.viewer; at = self.here
        return dict(hub='plugin_dev', project=dict(id='sample', revision=self.revision) if at else None, viewer=dict(id='you', name='You', owner=w),
                    may=dict(files_read=at and bool(f.get('read')), files_write=at and w and bool(f.get('write')), data=w and bool(self.app.get('data')), data_read=bool(self.app.get('data')), board=at and w and bool(self.app.get('board')),
                             previews=False, sites=[s['host'] for s in self.app.get('sites') or []]),
                    limits=dict(text=PC_TEXT_MAX, save_files=PC_SAVE_FILES, save_bytes=PC_SAVE_BYTES, item=PX_VALUE_MAX, batch=PX_BATCH, detail=self.room(), title=PC_ASK_TITLE))
    # -- files
    def files(self):
        out = {}
        for at, dirs, names in os.walk(self.project) if self.project else ():
            dirs[:] = sorted(d for d in dirs if not any(fnmatch.fnmatch(d, s) for s in SKIPPED))
            for n in names:
                f = Path(at) / n
                if len(out) < 5000 and not f.is_symlink() and f.is_file() and not any(fnmatch.fnmatch(n, s) for s in SKIPPED): out[f.relative_to(self.project).as_posix()] = f
        out.update(self.saved); return {k: v for k, v in sorted(out.items()) if v is not None}
    def digest(self, v):
        if isinstance(v, bytes): return hashlib.sha256(v).hexdigest(), len(v)
        st = v.stat(); key = (str(v), st.st_mtime_ns, st.st_size)
        if key not in self.hashes: self.hashes[key] = hashlib.sha256(v.read_bytes()).hexdigest()
        return self.hashes[key], st.st_size
    def files_list(self, prefix='', types=None):
        p = self.patterns('read'); need(isinstance(prefix, str) and (types is None or isinstance(types, list) and all(isinstance(t, str) for t in types)), 'bad', 'prefix is text and types a list of endings'); out = []
        for k, v in self.files().items():
            if k.startswith(prefix) and matches(p, k) and (not types or ending(k) in [t.lower().lstrip('.') for t in types]): h, size = self.digest(v); out.append(dict(path=k, size=size, hash=h))
        return dict(revision=self.revision, files=out)
    def one(self, path):
        p = self.patterns('read'); need(isinstance(path, str) and matches(p, path), 'not_approved', 'The plugin may not read that file'); v = self.files().get(path)
        need(v is not None, 'not_found', f'No file {path}'); return v if isinstance(v, bytes) else v.read_bytes()
    def files_text(self, path, revision=None):
        b = self.one(path); need(len(b) <= PC_TEXT_MAX, 'too_large', f'As text a file may hold up to {PC_TEXT_MAX // MIB} MB: read its bytes')
        try: return dict(path=path, text=b.decode('utf-8'), hash=hashlib.sha256(b).hexdigest(), size=len(b), revision=self.revision)
        except UnicodeDecodeError: raise Refused('bad', 'That file is not text: read its bytes') from None
    def files_read(self, path, offset=0, length=PC_PIECE, revision=None):
        b = self.one(path); need(whole(offset) and whole(length) and offset >= 0 and length >= 0, 'bad', 'offset and length are whole numbers'); cut = b[offset:offset + min(length or PC_PIECE, PC_PIECE)]
        return dict(path=path, hash=hashlib.sha256(b).hexdigest(), size=len(b), revision=self.revision, offset=offset, data=base64.b64encode(cut).decode(), more=offset + len(cut) < len(b))
    def files_save(self, files, summary=''):
        p = self.patterns('write'); self.change(); plan = {}; total = 0; had = self.files()
        need(isinstance(files, list) and 1 <= len(files) <= PC_SAVE_FILES and isinstance(summary, str), 'bad', f'Save 1 to {PC_SAVE_FILES} files at once, with a summary in words')
        for f in files:
            path = f.get('path') if isinstance(f, dict) else None; need(isinstance(path, str) and path and not re.search(r'[\\:\0]|^/|(^|/)\.{0,2}(/|$)', path), 'bad', 'A file has a path'); need(matches(p, path), 'not_approved', f'The plugin may not save {path}')
            given = [k for k in ('text', 'data', 'remove') if f.get(k) not in (None, False)]; need(len(given) == 1 and path not in plan, 'bad', f'{path}: give one of text, bytes or remove, and each path once')
            try: b = None if given[0] == 'remove' else f['text'].encode() if given[0] == 'text' else base64.b64decode(f['data'], validate=True)
            except (AttributeError, TypeError, ValueError, binascii.Error): raise Refused('bad', f'{path}: the content cannot be read') from None
            need(f.get('hash') is None or f['hash'] == (self.digest(had[path])[0] if path in had else ''), 'changed', f'Somebody changed {path} meanwhile'); total += len(b or b''); need(total <= PC_SAVE_BYTES, 'too_large', f'At most {PC_SAVE_BYTES // MIB} MB in one save'); plan[path] = b
        plan = {k: v for k, v in plan.items() if (k in had if v is None else k not in had or self.digest(had[k])[0] != hashlib.sha256(v).hexdigest())}
        if plan: self.saved.update(plan); self.revision += 1
        return dict(revision=self.revision, saved=len(plan))
    # -- data
    def coll(self, name):
        self.asked_for(self.app.get('data'), 'keep anything'); need(any(d['name'] == name for d in self.app['data']), 'bad', f'plugin.json names no collection {str(name)[:30]}'); return self.items.setdefault((self.here, name), {})
    def view(self, id, r, body=False): d = {k: r[k] for k in ('title', 'value', 'rev', 'made', 'updated', 'by', 'agent', 'made_by', 'made_agent')}; return dict(d, id=id, **(dict(text=r['text']) if body else {}))
    def usage(self): sizes = [r['size'] for (at, _), rows in self.items.items() if at == self.here for r in rows.values()]; return len(sizes), sum(sizes)
    def data_put_many(self, collection, items, who='You', agent=False):
        rows = self.coll(collection); self.change(); need(isinstance(items, list) and 1 <= len(items) <= PX_BATCH, 'bad', f'Save 1 to {PX_BATCH} items at once'); new = {}; count, used = self.usage()
        for x in items:
            need(isinstance(x, dict) and isinstance(x.get('id'), str) and re.fullmatch(r'[^\x00-\x1f\x7f]{1,200}', x['id']), 'bad', 'An item\'s id is text of 1 to 200 characters'); id = x['id']; old = new.get(id) or rows.get(id); rev = x.get('rev')
            title, text = x.get('title') or '', x.get('text') or ''; need(isinstance(title, str) and isinstance(text, str), 'bad', 'title and text are text'); value = json.dumps(x.get('value'), ensure_ascii=False, separators=(',', ':'))
            need(len(value.encode()) <= PX_VALUE_MAX and len(text.encode()) <= PX_TEXT_MAX, 'too_large', f'An item holds up to {PX_VALUE_MAX // 1024} KB'); need(rev is None or whole(rev), 'bad', 'rev is the number the item had when you read it')
            need(rev is None or rev == (old['rev'] if old else 0), 'changed', 'Somebody saved this meanwhile' if old else 'Somebody removed this meanwhile'); title = ' '.join(title.split())[:PX_TITLE_MAX]
            size = len(value.encode()) + len(text.encode()) + len(title.encode()) + len(id) + 120; used += size - (old['size'] if old else 0); count += not old; now = self.now()
            need(used <= PX_MB * MIB and count <= PX_ITEMS_MAX, 'full', f'This plugin keeps as much here as it may ({PX_MB} MB)')
            new[id] = dict(title=title, text=text, value=json.loads(value), rev=(old['rev'] if old else 0) + 1, made=old['made'] if old else now, updated=now, by=old['by'] if old and x.get('auto') else who, agent=old['agent'] if old and x.get('auto') else agent, made_by=old['made_by'] if old else who, made_agent=old['made_agent'] if old else agent, size=size)
        rows.update(new); return dict(saved=len(new))
    def data_put(self, collection, id, value, title='', text='', rev=None, auto=False): self.data_put_many(collection, [dict(id=id, value=value, title=title, text=text, rev=rev, auto=auto)]); return dict(rev=self.coll(collection)[id]['rev'])
    def data_get(self, collection, id): r = self.coll(collection).get(id); return self.view(id, r, True) if r else None
    def data_list(self, collection, prefix='', after='', limit=100, since=None):
        rows = self.coll(collection); need(isinstance(prefix, str) and isinstance(after, str) and whole(limit), 'bad', 'prefix and after are text, limit a whole number'); limit = max(1, min(limit, PX_PAGE))
        ids = sorted(i for i, r in rows.items() if i > after and i.startswith(prefix) and (since is None or r['updated'] > since)); return dict(items=[self.view(i, rows[i]) for i in ids[:limit]], next=ids[limit - 1] if len(ids) > limit else None, now=self.now())
    def data_remove(self, collection, ids): rows = self.coll(collection); self.change(); need(isinstance(ids, list) and 1 <= len(ids) <= 1000, 'bad', 'Name 1 to 1000 ids'); return dict(removed=sum(rows.pop(i, None) is not None for i in ids))
    def data_search(self, q, collection='', limit=30):
        self.asked_for(self.app.get('data'), 'keep anything'); need(isinstance(q, str) and q.strip(), 'bad', 'Say what to look for'); need(whole(limit), 'bad', 'limit is a whole number'); words = q.casefold().split()[:16]; out = []
        if collection: self.coll(collection)
        for (at, name), rows in self.items.items():
            for i, r in rows.items():
                body = (r['title'] + '\n' + r['text']).casefold()
                if at == self.here and collection in ('', name) and all(w in body for w in words): out.append((sum(6 * (w in r['title'].casefold()) + body.count(w) for w in words), dict(collection=name, id=i, title=r['title'], snippet=' '.join(r['text'][:260].split()), value=r['value'], updated=r['updated'])))
        return [x for _, x in sorted(out, key=lambda x: -x[0])[:max(1, min(limit, 100))]]
    def data_usage(self): self.asked_for(self.app.get('data'), 'keep anything'); n, size = self.usage(); return dict(items=n, bytes=size, limit=PX_MB * MIB)
    # -- the board: a task that is done after ten seconds
    def board(self): self.in_project(); self.asked_for(self.app.get('board'), 'ask agents for work')
    def board_ask(self, title, detail='', size='small', agent='', files=None):
        self.board(); self.change(); need(isinstance(title, str) and title.strip() and len(title) <= PC_ASK_TITLE and isinstance(detail, str), 'bad', f'A request has a title of up to {PC_ASK_TITLE} characters and a detail in words')
        need(len(detail) <= self.room(), 'too_large', f'The detail of a request is at most {self.room()} characters here'); need(size in ('small', 'big'), 'bad', 'size is small or big'); need(not agent or any(a['key'] == agent for a in self.m.get('agents') or []), 'bad', 'The plugin has no such agent')
        id = f'task-{len(self.asks) + 1}'; self.asks[id] = dict(title=title, at=self.now()); return dict(id=id, title=title)
    def ask_view(self, id): t = self.asks[id]; _, status, words = [s for s in self.STEPS if self.now() - t['at'] >= s[0]][-1]; return dict(id=id, title=t['title'], status=status, words=words, needs_you=False, updated=self.now(), by='You', at=t['at'])
    def board_list(self): self.board(); return [self.ask_view(i) for i in reversed(self.asks)]
    def board_get(self, id):
        self.board(); need(id in self.asks, 'not_found', 'The plugin asked for no such work here'); t = self.ask_view(id); done = t['status'] == 'done'
        return dict(t, result='This is a made-up answer of plugin_dev.py. On a hub an agent writes it.' if done else '', note='', tasks=[{k: t[k] for k in ('id', 'title', 'status', 'words')}], pictures=[dict(name=id + '/after-page.png', mime='image/png')] if done else [])
    def board_picture(self, id, name): need(any(p['name'] == name for p in self.board_get(id)['pictures']), 'not_found', 'No such picture'); return dict(mime='image/png', data=base64.b64encode(picture()).decode())
    # -- previews: nothing runs here, so a screen shows how it looks on a hub where they are off
    NO_PREVIEWS = 'This tool runs no previews. Try them on a hub'
    def previews_need(self): self.in_project(); self.asked_for(self.app.get('previews') is True, 'show previews')
    def previews_list(self): self.previews_need(); return dict(on=False, why=self.NO_PREVIEWS, can_start=False, start_why=self.NO_PREVIEWS, computers=[], previews=[], revision=self.revision)
    def previews_none(self, **a): self.previews_need(); raise Refused('refused', self.NO_PREVIEWS)
    METHODS = {'previews.list': previews_list, **dict.fromkeys(('previews.start', 'previews.start_task', 'previews.stop', 'previews.show', 'previews.hide', 'previews.pick'), previews_none), 'hello': hello, 'files.list': files_list, 'files.text': files_text, 'files.read': files_read, 'files.save': files_save, 'data.put': data_put, 'data.put_many': lambda self, collection, items: self.data_put_many(collection, items), 'data.get': data_get,
               'data.list': data_list, 'data.remove': data_remove, 'data.search': data_search, 'data.usage': data_usage, 'board.ask': board_ask, 'board.list': board_list, 'board.get': board_get, 'board.picture': board_picture}


# ---- serve: the pages ------------------------------------------------------------------------------------------------------------------------------------
TOKEN = 'plugin-dev-local'; AT = f'/oauth/plugin/{TOKEN}/'   # the form of address the hub's own page expects
def csp(base, sites):
    """The same rules as hubweb/plugin_web.py plugin_csp."""
    return (f"sandbox allow-scripts allow-forms; default-src 'none'; script-src {base} blob: 'wasm-unsafe-eval'; style-src {base} blob: 'unsafe-inline'; img-src {base} blob: data:; font-src {base} blob: data:; "
            f"media-src {base} blob: data:; worker-src {base} blob:; connect-src {base} blob: data:{''.join(' https://' + s for s in sites)}; object-src 'none'; frame-src 'none'; form-action 'none'; base-uri 'none'; frame-ancestors 'self'")
PAGE = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Plugin workbench</title><link rel="stylesheet" href="static/style.css"><link rel="stylesheet" href="dev.css">
<script src="static/js/ask.js" defer></script><script src="static/js/plugin-host.js" defer></script><script src="dev.js" defer></script></head><body><header><strong id="title">Plugin</strong><label>Screen <select id="screen"></select></label><label>Theme <select id="theme"><option>dark<option>light</select></label>
<label>Refuse every call with <select id="refuse"><option value="">nothing<option>off<option>not_approved<option>project<option>not_found<option>changed<option>too_large<option>full<option>busy<option>refused<option>bad<option>offline</select></label>
<label><input type="checkbox" id="viewer"> A viewer without rights</label><button id="again">Load again</button><button id="clear">Clear the list</button></header><main><div id="box"></div><ol id="log" aria-label="Every call"></ol></main><div id="notice" class="toasts" role="status"></div></body></html>'''
CSS = '''body{margin:0;height:100dvh;display:flex;flex-direction:column}header{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;padding:8px 12px;border-bottom:1px solid var(--line)}header label{display:flex;gap:6px;align-items:center;margin:0}header :is(select,input){width:auto;margin:0}
main{flex:1;display:grid;grid-template-columns:minmax(0,1fr) minmax(220px,360px);min-height:0;max-width:none;margin:0;padding:0}.ph{height:100%;border-radius:0}#log{margin:0;padding:8px 8px 8px 36px;overflow:auto;font:12px/1.5 var(--mono);border-left:1px solid var(--line)}#log li{overflow-wrap:anywhere;margin-bottom:6px}#log .bad{color:var(--danger)}
@media(max-width:760px){main{grid-template-columns:1fr;grid-template-rows:2fr 1fr}#log{border:0;border-top:1px solid var(--line)}}'''
JS = '''/* The page around the screen: the hub's own plugin-host.js, with answers from plugin_dev.py and a list of every call. */
const $=id=>document.getElementById(id);
function el(tag,text,cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n}
function notice(text,bad){const n=el('div',text,'toast'+(bad?' error':''));$('notice').append(n);setTimeout(()=>n.remove(),5000)}
const calls=new Map(),brief=v=>{const s=JSON.stringify(v,(k,x)=>x instanceof ArrayBuffer||ArrayBuffer.isView(x)?`<${x.byteLength} bytes>`:x)??'';return s.length>300?s.slice(0,300)+'\\u2026':s};
function line(text,cls){const n=el('li',text,cls);$('log').append(n);while($('log').children.length>500)$('log').firstChild.remove();n.scrollIntoView({block:'nearest'});return n}
const Channel=MessageChannel;window.MessageChannel=function(){   // so that the list shows what goes over the line itself
  const c=new Channel(),p=c.port1,post=p.postMessage.bind(p);
  p.addEventListener('message',({data:m})=>{if(m&&m.call)calls.set(m.n,[line(m.call+' '+brief(m.args)),performance.now()])});
  p.postMessage=(m,move)=>{const had=calls.get(m.n);if(m.event)line('event '+m.event);else if(had&&!m.progress){calls.delete(m.n);had[0].append(el('div',(m.error?m.error.code+': '+m.error.message:'\\u2192 '+brief(m.ok))+' ('+Math.round(performance.now()-had[1])+' ms)',m.error?'bad':''))}post(m,move||[])};return c;
};
async function api(op,args={}){
  const refuse=$('refuse').value;if(op==='plugin_call'&&args.method!=='hello'&&refuse==='offline')throw Object.assign(Error('The hub cannot be reached.'),{unreachable:true});
  const r=await fetch('dev/call',{method:'POST',headers:{'Content-Type':'application/json','X-Plugin-Dev':'1'},body:JSON.stringify({op,args,refuse,viewer:$('viewer').checked})}),d=await r.json();if(!r.ok)throw Error(d.error);return d;
}
let host=null,about=null;
async function start(){
  if(host)host.close();calls.clear();about=await api('about');$('title').textContent=about.name;document.title=about.name+' \\u00b7 Plugin workbench';
  const was=$('screen').value||decodeURIComponent(location.hash.slice(1).split('/')[0]);$('screen').replaceChildren(...about.screens.map(s=>{const o=el('option',s.title);o.value=s.key;return o}));$('screen').value=about.screens.some(s=>s.key===was)?was:about.screens[0].key;
  const s=about.screens.find(s=>s.key===$('screen').value),hash=location.hash.slice(1).split('/');
  host=pluginMount($('box'),{plugin:about.id,screen:s.key,project:s.where==='hub'?'':'sample',params:hash[0]===s.key?pluginParamsRead(hash[1]):{},onTitle:t=>{$('title').textContent=about.name+': '+t},
    onParams:p=>history.replaceState(null,'','#'+[s.key,pluginParamsText(p)].filter(Boolean).join('/')),openFile:p=>notice('The hub would open the file '+p),openTask:t=>notice('The hub would open the task '+t)});
}
$('theme').onchange=()=>{document.documentElement.dataset.theme=$('theme').value};document.documentElement.dataset.theme='dark';$('screen').onchange=$('viewer').onchange=$('again').onclick=()=>start().catch(e=>notice(e.message,true));$('clear').onclick=()=>$('log').replaceChildren();
start().catch(e=>notice(e.message,true));
'''


def hub_static(given=''):
    """The hub's own files the page needs: from --hub-files, or the copy this tool came with."""
    for d in ([Path(given), Path(given) / 'static'] if given else [HERE.parent.parent / 'static']):
        if all((d / f).is_file() for f in ('plugin-sdk.js', 'plugin-ui.css', 'style.css', 'js/ask.js', 'js/plugin-host.js')): return d.resolve()
    raise SystemExit('This needs a copy of the hub, 1.310.0 or newer: give its folder with --hub-files FOLDER.')


def server(folder, project=None, port=0, static=None):
    """The server, bound to this computer alone. The caller runs serve_forever()."""
    folder = Path(folder).resolve(); static = static or hub_static(); mock = Mock(folder, project)
    class Handler(BaseHTTPRequestHandler):
        server_version = 'plugin_dev'; sys_version = ''
        def log_message(self, *a): pass
        def answer(self, data, kind, status=200, **headers):
            data = data if isinstance(data, bytes) else data.encode('utf-8'); self.send_response(status)
            for k, v in {'Content-Type': kind, 'Content-Length': str(len(data)), 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', **{k.replace('_', '-'): v for k, v in headers.items()}}.items(): self.send_header(k, v)
            self.end_headers(); self.wfile.write(data)
        def json(self, d, status=200): self.answer(json.dumps(d), 'application/json', status)
        def ours(self): return self.headers.get('Host', '') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')   # no other name leads here (DNS rebinding)
        def do_GET(self):
            path = unquote(self.path.split('?')[0])
            if not self.ours(): return self.answer('Open http://127.0.0.1 with the port of this tool.', 'text/plain', 403)
            if path.startswith(AT): return self.plugin(path[len(AT):])
            page = {'/': (PAGE, 'text/html; charset=utf-8'), '/dev.js': (JS, MIME['js']), '/dev.css': (CSS, MIME['css'])}.get(path)
            if page: return self.answer(*page, Content_Security_Policy="default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
            name = path[len('/static/'):] if path.startswith('/static/') else ''
            if good_path(name) and ending(name) in ('js', 'css') and (static / name).is_file(): return self.answer((static / name).read_bytes(), MIME[ending(name)])
            self.answer('Nothing here.', 'text/plain', 404)
        def plugin(self, path):
            hubs = {'_hub/aihub.js': 'plugin-sdk.js', '_hub/aihub.css': 'plugin-ui.css'}; cors = {'Access_Control_Allow_Origin': 'null'} if self.headers.get('Origin') == 'null' else {}
            f = static / hubs[path] if path in hubs else next((d / path for d in (folder, folder / '.parts') if good_path(path) and (d / path).is_file() and not (d / path).is_symlink()), None)
            if not f or path == 'plugin.json' or ending(path) not in PA_TYPES or path.lower().endswith('.html') and self.headers.get('Sec-Fetch-Dest', 'iframe') != 'iframe': return self.answer('Nothing here. A plugin\'s screen opens inside the hub.', 'text/plain', 404, **cors)
            self.answer(f.read_bytes(), MIME.get(ending(path), 'application/octet-stream'), Content_Security_Policy=csp(f'http://{self.headers["Host"]}{AT}', [s['host'] for s in mock.app.get('sites') or []]), **cors)
        def do_POST(self):
            size = self.headers.get('Content-Length', ''); origin = self.headers.get('Origin', '')
            if self.path != '/dev/call' or not self.ours() or origin != f'http://{self.headers["Host"]}' or not self.headers.get('X-Plugin-Dev') or not size.isdigit() or int(size) > 72 * MIB: return self.json(dict(error='Not from this page.'), 403)
            try:
                q = json.loads(self.rfile.read(int(size))); op, a = q['op'], q.get('args') or {}; screens = [dict(s, where=s.get('where', 'project')) for s in mock.app.get('screens', [])]; at = bool(a.get('project_id'))
                if op == 'about': m = mock.manifest(); return self.json(dict(id=m['id'], name=m['name'], screens=[dict(s, where=s.get('where', 'project')) for s in mock.app['screens']]))
                if op == 'plugin_screens': return self.json(dict(opens=[], screens=[dict(plugin=mock.m['id'], name=mock.m['name'], key=s['key'], title=s['title'], where=s['where'], ready=True, why='') for s in screens if (s['where'] == 'project') == at]))
                if op == 'plugin_open': s = next(s for s in screens if s['key'] == a.get('screen')); return self.json(dict(url=AT[1:] + (s.get('entry') or 'index.html'), title=s['title'], name=mock.m['name'], version=mock.m['version'], plugin=mock.m['id'], screen=s['key'], project=dict(id='sample', name='Sample project') if at else None))
                if op == 'plugin_call': return self.json(mock.call(a.get('method'), a.get('args'), bool(q.get('viewer')), str(q.get('refuse') or ''), at))
                self.json(dict(error='Unknown operation'), 400)
            except (KeyError, StopIteration, ValueError, OSError) as e: self.json(dict(error=f'{type(e).__name__}: {e}'[:300]), 400)
    s = ThreadingHTTPServer(('127.0.0.1', port), Handler); s.daemon_threads = True; s.mock = mock; return s


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = p.add_subparsers(dest='do', required=True)
    for name in ('new', 'check', 'serve', 'zip'): sub.add_parser(name).add_argument('folder', type=Path)
    c = sub.choices; c['new'].add_argument('--id', default=''); c['new'].add_argument('--name', default=''); c['zip'].add_argument('out', nargs='?')
    c['serve'].add_argument('--project', type=Path); c['serve'].add_argument('--port', type=int, default=8765); c['serve'].add_argument('--hub-files', default='')
    a = p.parse_args(argv)
    if a.do == 'new': print(f'Made {make_new(a.folder, a.id, a.name)} in {a.folder}. Try it: plugin_dev.py serve {a.folder}'); return 0
    if not a.folder.is_dir(): raise SystemExit(f'There is no folder {a.folder}.')
    if a.do == 'zip': print(f'Packed {pack(a.folder, a.out)}'); return 0
    got = check(a.folder)
    for k, head in (('hub', 'The hub refuses this:'), ('frame', 'This does not work in the locked frame:'), ('look', 'Worth a look:')):
        if got[k]: print(head + '\n' + '\n'.join('- ' + x for x in got[k]) + '\n')
    if a.do == 'check': print('' if got['hub'] or got['frame'] else 'Nothing in the way: the hub takes this plugin.', end='' if got['hub'] or got['frame'] else '\n'); return 1 if got['hub'] or got['frame'] else 0
    if got['hub']: return 1
    if a.project and not a.project.is_dir(): raise SystemExit(f'There is no folder {a.project}.')
    try: s = server(a.folder, a.project, a.port, hub_static(a.hub_files))
    except OSError as e: raise SystemExit(f'Port {a.port} cannot be used ({e.strerror}): choose another with --port.')
    print(f'Open http://127.0.0.1:{s.server_port}/ in your browser. Change a file and press Load again. Ctrl+C ends it.')
    try: s.serve_forever()
    except KeyboardInterrupt: print()
    finally: s.server_close()
    return 0


if __name__ == '__main__': sys.exit(main())
