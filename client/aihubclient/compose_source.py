"""What Docker Compose may open for a project's deploy (client aihub-1.105.0, hub 1.327.0; docs/deploy-targets.md, "Files from outside the project").

`docker compose` opens files while it only reads a compose file: the ones named by include, by a service's extends, env_file and label_file. By the time
docker_deploy.py sees the finished configuration, their text is already in it. So Compose never gets the project's own file. This client reads it
(break_in_yaml.py), checks every such path, and writes a copy into the project's .aihub/compose folder with those paths written out whole; Compose
gets the copy. The files it includes or extends are read, checked and copied the same way. A path must be written out (no ${VARIABLE}), be a file and
lie inside the project's folder, links followed. Everything else stays as the project wrote it, its variables too: docker_deploy.problems checks those
values once Compose has filled them in.

prepared(f, root) -> (the copy, []) or (None, [what is in the way, ...])."""
import json
import os
import re
import shutil
from pathlib import Path

from . import break_in_yaml as yaml

FILES = 40   # compose files of one deploy, included and extended ones counted
_KEEP = re.compile(r'[+-]?[A-Za-z0-9._][A-Za-z0-9+._-]*')   # a plain word that YAML may take for a number, a date or yes and no: stays plain


class Refused(ValueError):
    pass


def _inside(p, root):
    try:
        p, r = Path(os.path.realpath(str(p))), Path(os.path.realpath(str(root)))
    except (OSError, ValueError):
        return False
    return p == r or r in p.parents


# characters that YAML does not take as they are: they go in as an escape
_ODD = re.compile('[' + ''.join(f'{chr(a)}-{chr(b)}' for a, b in ((127, 159), (0x2028, 0x2029), (0xD800, 0xDFFF), (0xFEFF, 0xFEFF), (0xFFFE, 0xFFFF))) + ']')


def _text(s):
    return _ODD.sub(lambda m: chr(92) + 'u%04x' % ord(m.group(0)), json.dumps(s, ensure_ascii=False))


def written(x):
    """The tree as YAML again. Quoted text stays quoted and a plain number, date or true stays plain, so Compose sees the kinds the project wrote."""
    if isinstance(x, dict):
        return '{' + ',\n'.join(_text(str(k)) + ': ' + written(v) for k, v in x.items()) + '}'
    if isinstance(x, list):
        return '[' + ',\n'.join(written(v) for v in x) + ']'
    if x is None:
        return 'null'
    return str(x) if isinstance(x, yaml.Plain) and _KEEP.fullmatch(x) else _text(str(x))


def _source_end(text):
    """Where the source of a short volume ("SOURCE:TARGET") ends; a colon inside ${...} does not count."""
    deep = 0
    for i, c in enumerate(text):
        if text.startswith('${', i):
            deep += 1
        elif c == '}' and deep:
            deep -= 1
        elif c == ':' and not deep and not (i == 1 and text[2:3] in ('\\', '/') and text[0].isalpha() and os.name == 'nt'):
            return i
    return -1


class _Copies:
    def __init__(self, root):
        self.root, self.names, self.done, self.found = Path(root), {}, [], []
        self.folder = self.root / '.aihub' / 'compose'

    def rel(self, p):
        try:
            return Path(p).relative_to(self.root).as_posix()
        except ValueError:
            return str(p)

    def say(self, text):
        if text not in self.found:
            self.found.append(text)

    def path(self, p, base, what, folder=False, may_miss=False):
        """The whole path that `p` means from `base`, as a compose value; None (and a reason noted) when it may not be opened."""
        if not isinstance(p, str) or not p.strip():
            return self.say(f'{what} names no file')
        if '$' in p:
            return self.say(f'{what} is named with a variable ({p[:120]}); write the path out')
        full = os.path.normpath(os.path.join(str(base), p))
        if not _inside(full, self.root):
            return self.say(f'{what} outside the project folder is refused ({p[:120]})')
        if not may_miss and not (os.path.isdir(full) if folder else os.path.isfile(full)):
            return self.say(f'{what} is not in the project ({p[:120]})')
        return full

    def env(self, folder):
        if os.path.lexists(os.path.join(folder, '.env')) and not _inside(os.path.join(folder, '.env'), self.root):
            self.say(f'.env outside the project folder is refused ({self.rel(folder)}/.env is a link)')

    def copy(self, f, base, whole):
        """The copy of compose file `f`, whose paths count from `base`. whole: write out its build and volume paths too, because a service in another
        file extends it and Compose would count them from the copy's own folder."""
        key = (os.path.realpath(f), str(base), whole)
        if key in self.names:
            return self.names[key]
        if len(self.names) >= FILES:
            raise Refused(f'more than {FILES} compose files take each other in')
        name = self.names[key] = str(self.folder / f'{len(self.names)}.yaml')
        label = self.rel(f)
        try:
            if os.path.getsize(f) > yaml.MOST:
                raise Refused(f'{label} is larger than {yaml.MOST // 1024} KB')
            tree = yaml.read(Path(f).read_text(encoding='utf-8'))
        except yaml.Unread as e:
            raise Refused(f'{label} could not be read here, so what it opens is not known: {e}') from None
        except UnicodeDecodeError:
            raise Refused(f'{label} is not UTF-8 text') from None
        except OSError as e:
            raise Refused(f'{label} could not be opened: {e.strerror}') from None
        self.env(base)
        self.include(tree, base, label)
        services = tree.get('services')
        for n, s in services.items() if isinstance(services, dict) else ():
            if isinstance(s, dict):
                self.service(s, base, n if label == self.main else f'{label}, {n}', whole)
        self.done.append((name, tree))
        return name

    def include(self, tree, base, label):
        if tree.get('include') is None:
            return
        got, out = tree['include'], []
        for x in got if isinstance(got, list) else [got]:
            x = dict(x) if isinstance(x, dict) else {'path': x}
            paths = [self.path(p, base, f'{label}: include') for p in (x.get('path') if isinstance(x.get('path'), list) else [x.get('path')])]
            if not paths or None in paths:
                continue
            home = os.path.dirname(paths[0])
            if x.get('project_directory') is not None:
                home = self.path(x['project_directory'], base, f'{label}: project_directory of an include', folder=True)
                if home is None:
                    continue
            one = {'path': [_as_value(self.copy(p, home, False)) for p in paths], 'project_directory': _as_value(home)}
            if x.get('env_file') is not None:
                files = x['env_file'] if isinstance(x['env_file'], list) else [x['env_file']]
                one['env_file'] = [_as_value(self.path(p, base, f'{label}: env_file of an include') or '') for p in files]
            out.append(one)
        tree['include'] = out

    def service(self, s, base, n, whole):
        e = s.get('extends')
        if isinstance(e, dict) and e.get('file') is not None:
            p = self.path(e['file'], base, f'{n}: extends a file that')
            if p:
                s['extends'] = dict(e, file=_as_value(self.copy(p, os.path.dirname(p), True)))
        for key in ('env_file', 'label_file'):
            if s.get(key) is None:
                continue
            out = []
            for x in s[key] if isinstance(s[key], list) else [s[key]]:
                miss = isinstance(x, dict) and str(x.get('required')).lower() == 'false'
                p = self.path(x.get('path') if isinstance(x, dict) else x, base, f'{n}: {key}', may_miss=miss)
                if p:
                    out.append(dict(x, path=_as_value(p)) if isinstance(x, dict) else _as_value(p))
            s[key] = out
        if whole:
            self.whole(s, base, n)

    def at(self, p, base, what):
        """A path of an extended file written out whole. Whether it lies inside the project is checked on the finished configuration."""
        p = str(p)
        if p.startswith(('/', '~')) or '://' in p or p.startswith(('git@', 'service:')) or os.path.isabs(p):
            return p
        if '$' in p:
            self.say(f'{what} is named with a variable ({p[:120]}); in a file that another one extends, write the path out')
            return p
        return _as_value(os.path.normpath(os.path.join(str(base), p)))

    def whole(self, s, base, n):
        s.pop('develop', None)   # only `docker compose watch` reads it
        b = s.get('build')
        if b is not None:
            b = dict(b) if isinstance(b, dict) else {'context': b}
            b['context'] = self.at(b.get('context') or '.', base, f'{n}: its build context')
            more = b.get('additional_contexts')
            if isinstance(more, list):
                more = dict(str(x).partition('=')[::2] for x in more)
            if isinstance(more, dict):
                b['additional_contexts'] = {k: self.at(v, base, f'{n}: an additional build context') for k, v in more.items()}
            s['build'] = b
        out = []
        for v in s.get('volumes') or [] if isinstance(s.get('volumes'), list) else []:
            if isinstance(v, dict):
                if v.get('type') == 'bind' and v.get('source') is not None:
                    v = dict(v, source=self.at(v['source'], base, f'{n}: a bind mount'))
            elif isinstance(v, str) and _source_end(v) > 0:
                i = _source_end(v)
                if v[0] in '.$':
                    v = self.at(v[:i], base, f'{n}: a volume') + v[i:]
            out.append(v)
        if out:
            s['volumes'] = out

    def run(self, f):
        self.main = self.rel(f)
        try:
            if not _inside(f, self.root):
                raise Refused('the compose file is a link to a file outside the project folder')
            self.env(str(self.root))
            top = self.copy(str(f), str(Path(f).parent), False)
        except Refused as e:
            self.say(str(e))
        except RecursionError:
            self.say('the compose file is too deep')
        if self.found:
            return None, self.found
        shutil.rmtree(self.folder, ignore_errors=True)
        self.folder.mkdir(parents=True, exist_ok=True)
        for name, tree in self.done:
            Path(name).write_text(written(tree) + '\n', encoding='utf-8')
        return Path(top), []


def _as_value(path):
    return str(path).replace('$', '$$')


def prepared(f, root):
    return _Copies(root).run(Path(f))
