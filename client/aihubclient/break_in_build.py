"""A project's Dockerfile, read and written out again by this client (break-in test, client aihub-1.104.0; docs/break-in-test.md, "How the box is sealed").

What RUN does in a build has a network of its own, as in every build. But ADD from an address, FROM, COPY --from and the program that reads the file (syntax) are
fetched by Docker itself, which stands where this computer stands: it reaches this computer's own services and the home network, and it has images that are nobody
else's. So Docker never gets the project's Dockerfile. This module takes it apart, refuses what it does not know, and writes a new one: one line for each
instruction, no comments, every step under a name of this box, every image checked by the caller and pinned. What Docker reads is then what was looked at.

read(text, args, contexts) -> Recipe; recipe.images: the images it takes; recipe.text(pin, tag): the new file; recipe.step(name): a step's new name."""
import json
import re

MOST = 256 * 1024
REGISTRIES = ('docker.io', 'registry-1.docker.io', 'ghcr.io', 'quay.io', 'mcr.microsoft.com', 'gcr.io', 'public.ecr.aws', 'registry.k8s.io', 'registry.gitlab.com', 'lscr.io', 'cgr.dev', 'docker.elastic.co')
WORDS = ('FROM', 'ADD', 'COPY', 'RUN', 'ARG', 'ENV', 'LABEL', 'EXPOSE', 'ENTRYPOINT', 'VOLUME', 'USER', 'WORKDIR', 'STOPSIGNAL', 'HEALTHCHECK', 'SHELL', 'CMD', 'MAINTAINER')
STAGE = r'[a-z][a-z0-9_.-]{0,100}'
IMAGE = re.compile(r'(?:[a-z0-9]+(?:(?:\.|_{1,2}|-+)[a-z0-9]+)*(?:/|(?=[:@]|$))){1,8}(?::[A-Za-z0-9_][A-Za-z0-9_.-]{0,127})?(?:@sha256:[0-9a-f]{64})?')


class Refused(ValueError):
    """Something in the Dockerfile that a break-in test does not build."""


def image_fault(ref):
    """Why an image of this name is not taken, or ''. Only the well-known public places: any other name may lead to this computer or the home network."""
    if len(ref) > 300 or not IMAGE.fullmatch(ref):
        return 'that is not the plain name of an image'
    head, slash, _ = ref.partition('/')
    if slash and ('.' in head or head == 'localhost') and head not in REGISTRIES:
        return 'images come from the well-known public registries only'
    return ''


def _flags(rest):
    """([(name, value)] at the start of an instruction, what follows)"""
    out = []
    while rest.startswith('--'):
        m = re.match(r'--([a-z-]+)(?:=(\S*))?(?:[ \t]+|$)', rest)
        if not m or re.search(r'["\'\\]', m.group(2) or ''):
            raise Refused(f'{rest[:40]}: a flag that is not plain')
        out.append((m.group(1), m.group(2)))
        rest = rest[m.end():]
    return out, rest


def rows(text):
    """[(WORD, the rest)] of a Dockerfile, its lines joined as Docker joins them."""
    text = text.removeprefix('\ufeff').replace('\r\n', '\n')
    if len(text) > MOST:
        raise Refused(f'it is larger than {MOST // 1024} KB')
    odd = re.search('[\x00-\x08\x0b-\x1f\x7f-\x9f\u00a0\u1680\u2000-\u200f\u2028-\u202f\u205f-\u206f\u3000\ufeff\ufffd]', text)
    if odd:
        raise Refused(f'it holds a character that does not belong in it (U+{ord(odd.group(0)):04X})')
    out, parts = [], None

    def end():
        rest = ''.join(parts).strip(' \t')
        if re.search(r'(?<!\\)\\$', rest):
            raise Refused(f'{word}: a line that ends in \\ twice')
        if word in ('RUN', 'COPY', 'ADD') and '<<' in rest:
            raise Refused(f'{word} with << : put those lines into a file of the project, or join them with &&')
        out.append((word, rest))
    for line in text.split('\n'):
        bare = line.strip(' \t')
        if not bare or bare[0] == '#':
            if parts is None and re.match(r'#[ \t]*escape[ \t]*=[ \t]*[^\\ \t]', bare, re.I) and not out:
                raise Refused('escape is something else than \\')
            continue
        more = bare[-1] == '\\' and bare[-2:-1] != '\\'     # two of them are one that is meant, and the line ends there
        piece = line.rstrip(' \t')[:-1] if more else line
        if parts is None:
            m = re.match(r'[ \t]*([A-Za-z]+)(?=[ \t]|$)(.*)', piece, re.S)
            if not m or m.group(1).upper() not in WORDS:
                raise Refused(f'{bare[:40]}: an instruction that is not built here')
            word, parts = m.group(1).upper(), [m.group(2)]
        else:
            parts.append(piece)
        if not more:
            end()
            parts = None
    if parts is not None:
        end()
    if not out or out[0][0] not in ('FROM', 'ARG'):
        raise Refused('it begins with something else than FROM or ARG')
    return out


class Recipe:
    def __init__(self):
        self.lines, self.images, self.steps = [], [], {}     # a line: text and ('image', name) and ('own', name) one after the other; steps: {name: number}

    def take(self, ref):
        why = image_fault(ref)
        if why and ref not in self.allowed:
            raise Refused(f'the image {ref[:80]}: {why}')
        if ref not in self.images:
            self.images.append(ref)
        return 'image', ref

    allowed = ()

    def step(self, name):
        """A step by its name or number: a name of this box, which no image can have; None when there is none."""
        n = self.steps.get(name.lower(), int(name) if re.fullmatch('[0-9]{1,4}', name) and int(name) < len(set(self.steps.values())) else None)
        return None if n is None else f's{n}'

    def text(self, pin=lambda ref: ref, tag='box'):
        return '\n'.join(''.join(x if isinstance(x, str) else pin(x[1]) if x[0] == 'image' else f'{tag}-{x[1]}' for x in line) for line in self.lines) + '\n'


def read(text, args=None, contexts=(), allowed=lambda ref: False):
    """The recipe of a Dockerfile. args: the build arguments of the compose file; contexts: names of its additional_contexts, which stand for steps; allowed(ref):
    whether agent.json names this image."""
    out, args, known, names, count, caches = Recipe(), dict(args or {}), {}, {c.lower() for c in contexts}, 0, 0

    class Known:
        def __contains__(self, ref):
            return allowed(ref)
    out.allowed = Known()

    def source(ref, number=False):
        """A step of this file, by its name (where Docker takes one, also by its number), one of the compose file's contexts, or an image."""
        if ref.lower() in names:
            return ref
        if ref.lower() in out.steps or number and ref.isascii() and ref.isdigit():
            if out.step(ref) is None:
                raise Refused(f'there is no step {ref[:20]}')
            return 'own', out.step(ref)
        return out.take(ref)

    for word, rest in rows(text):
        if word == 'ARG':
            for part in rest.split():
                m = re.fullmatch(r'([A-Za-z_]\w*)(?:=(.*))?', part)
                if m and m.group(1).upper().startswith('BUILDKIT_'):
                    raise Refused('ARG BUILDKIT_...: that steers Docker itself')
                if count:
                    continue
                value = re.sub(r'^(["\'])([^"\'\\$]*)\1$', r'\2', m.group(2) or '') if m else ''
                if not m or re.search(r'["\'\\$]', value):   # these can stand in FROM: only plain ones
                    raise Refused('ARG before the first FROM that is not plain')
                known[m.group(1)] = args.get(m.group(1), value)
            out.lines.append(['ARG ' + rest])
        elif word == 'FROM':
            flags, rest = _flags(rest)
            m = re.fullmatch(r'(\S+)(?:[ \t]+[Aa][Ss][ \t]+(\S+))?', rest)
            if not m or any(k != 'platform' for k, v in flags):   # platform is left out: the copy is built for this computer, whose image was looked at
                raise Refused('FROM that is not plain')
            ref = re.sub(r'\$(?:([A-Za-z_]\w*)|\{([A-Za-z_]\w*)(?::?-([\w./:@-]*))?\})', lambda x: known.get(x.group(1) or x.group(2)) or x.group(3) or '$', m.group(1))
            if '$' in ref or not ref:
                raise Refused(f'FROM {m.group(1)[:60]}: its variables have no value here')
            name = m.group(2)
            if name and not re.fullmatch(STAGE, name.lower()):
                raise Refused('a step whose name is not plain')
            out.lines.append(['FROM ', ref if ref == 'scratch' else source(ref), ' AS ', ('own', f's{count}')])
            out.steps[f'\0{count}'] = count
            if name:
                if name.lower() in out.steps or name.lower() in names:
                    raise Refused(f'two steps named {name[:40]}')
                out.steps[name.lower()] = count
            count += 1
        elif word in ('COPY', 'ADD'):
            flags, rest = _flags(rest)
            line = [word + ' ']
            for k, v in flags:
                if k == 'from' and word == 'COPY' and v and '$' not in v:
                    line += ['--from=', source(v, True), ' ']
                elif k in ('chown', 'chmod', 'link', 'parents', 'exclude') and (v is None or re.fullmatch(r'[\w:.,/*${}+-]+', v)):
                    line.append(f'--{k}' + ('' if v is None else '=' + v) + ' ')
                else:
                    raise Refused(f'{word} --{k} is not built here')
            if word == 'ADD':
                plain = rest
                if rest[:1] == '[':
                    try:
                        plain = ' '.join(json.loads(rest))
                    except (ValueError, TypeError, RecursionError):
                        plain = '$'
                if re.search(r'[^\w./ \t*?+-]', plain):
                    raise Refused('ADD from an address, or with variables or quotes: use COPY for files, and RUN curl for a download')
            out.lines.append([*line, rest])
        elif word == 'RUN':
            flags, rest = _flags(rest)
            line = ['RUN ']
            for k, v in flags:
                if k == 'network' and v in ('default', 'none'):
                    line.append(f'--network={v} ')
                    continue
                if k != 'mount' or not v or re.search(r'[^\w=,./:@+-]', v):
                    raise Refused(f'RUN --{k}={str(v)[:40]} is not built here')
                opts = [x.partition('=')[::2] for x in v.split(',')]
                kind = dict(opts).get('type', 'bind')
                if kind not in ('bind', 'cache', 'tmpfs', 'secret') or any(a.lower() != a or a in ('src-from',) for a, _ in opts):
                    raise Refused(f'RUN --mount=type={kind} is not built here')
                parts = []
                for a, b in opts:
                    if a == 'from':
                        parts.append(['from=', source(b)])
                    elif not (a == 'id' and kind == 'cache'):
                        parts.append([a + ('=' + b if b else '')])
                if kind == 'cache':   # a cache of this box alone: under its usual name other builds on this computer would share it
                    caches += 1
                    parts.append(['id=', ('own', f'c{caches}')])
                line.append('--mount=')
                for i, x in enumerate(parts):
                    line += ([','] if i else []) + x
                line.append(' ')
            if not rest:
                raise Refused('RUN with nothing to run')
            out.lines.append([*line, rest])
        else:
            out.lines.append([word + ' ' + rest])
    if not count:
        raise Refused('it has no FROM')
    return out
