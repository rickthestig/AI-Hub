"""Look for AI on this computer and tell the hub (client aihub-1.72.0, hub 1.144.0; docs/setup-discovery.md).

Only when the hub's owner turned on "Let computers look for AI on themselves" (Settings, General, Setup and routing), and never when this
computer's agent.json says "look_for_ai": false. At each check-in the receiver asks the hub whether to look (setup_found_report with no
report); the hub says yes when the last report is 30 minutes old or an owner pressed Rescan.

What it looks at, on this computer only:
- GPUs, from the tools their drivers already installed (nvidia-smi, rocm-smi), and Apple silicon from the platform;
- whether Docker can hand a GPU to a container (an "nvidia" runtime in `docker info`), only where Docker is installed;
- model services that answer on this computer's own loopback address at their usual ports: Ollama 11434, LM Studio 1234, llama.cpp 8080,
  vLLM 8000. One GET each, a short timeout, no proxy, no key; only the model names are kept.

It scans no network, sends no key or file, downloads nothing, installs nothing, starts nothing and changes nothing on this computer.

Client aihub-1.73.0 (hub 1.145.0) also sends this computer's CPU count, memory and free disk in its home folder, and runs a test an owner
pressed in Setup and routing: one tiny fixed prompt to a model the service already lists, on 127.0.0.1, at most 8 tokens back. It reports
whether an answer came, the seconds and the token count, never the answer. A model the service does not list is refused here, so a test never
pulls one. "test_local_ai": false in agent.json refuses every test.

Client aihub-1.75.0 (hub 1.147.0) also does the model jobs an owner confirmed in Setup and routing, only in this computer's own Ollama:
Details reads a model's size, size class, number format and license from the Ollama library (registry.ollama.ai, nothing downloaded);
Download asks the local Ollama to pull it, in the background, and reports progress at each check-in (Ollama checks every part and picks up an
interrupted download); Remove deletes a model the hub downloaded. It follows the owner's limits: nothing while paused or in quiet hours (this
computer's own clock), and a test keeps the model loaded only as long as the owner set. "manage_local_models": false in agent.json refuses
every model job. It never installs Ollama, a driver or anything else.
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

SERVICES = (('ollama', 11434, '/api/tags'), ('lm-studio', 1234, '/v1/models'), ('llama.cpp', 8080, '/v1/models'), ('vllm', 8000, '/v1/models'))
MAX_GPUS, MAX_MODELS, READ_LIMIT = 8, 30, 262144
_ASKED = [0.0]   # when this receiver last asked the hub (monotonic)
ASK_EVERY = 540  # the receiver checks in every 10 minutes; never ask more often than this


def _run(cmd, timeout=6):
    exe = shutil.which(cmd[0])
    if not exe:
        return None
    try:
        r = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None
    return r.stdout if r.returncode == 0 else None


def _clean(text, n=80):
    return ' '.join(str(text).split())[:n]


def gpus():
    """[{vendor, name, memory_mb, shared}] from the tools already on this computer. Missing tools mean no entry, never an error."""
    out = []
    for line in (_run(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader,nounits']) or '').splitlines():
        name, _, mem = line.rpartition(',')
        try:
            out.append(dict(vendor='nvidia', name=_clean(name) or 'NVIDIA GPU', memory_mb=int(float(mem.strip())), shared=False))
        except ValueError:
            continue
    text = _run(['rocm-smi', '--showproductname', '--showmeminfo', 'vram', '--json'])
    if text:
        try:
            cards = json.loads(text)
        except ValueError:
            cards = {}
        for card in (cards.values() if isinstance(cards, dict) else []):
            if not isinstance(card, dict):
                continue
            name = card.get('Card series') or card.get('Card SKU') or card.get('Card model') or 'AMD GPU'
            total = card.get('VRAM Total Memory (B)')
            try:
                mem = int(int(total) / 1048576) if total is not None else None
            except (TypeError, ValueError):
                mem = None
            out.append(dict(vendor='amd', name=_clean(name), memory_mb=mem, shared=False))
    if sys.platform == 'darwin' and platform.machine() == 'arm64':
        out.append(dict(vendor='apple', name='Apple silicon GPU', memory_mb=None, shared=True))
    return out[:MAX_GPUS]


def gpu_containers():
    """True when Docker here lists an NVIDIA runtime, False when Docker answers without one, None when Docker isn't here or doesn't answer."""
    text = _run(['docker', 'info', '--format', '{{json .Runtimes}}'], timeout=8)
    if text is None:
        return None
    try:
        runtimes = json.loads(text)
    except ValueError:
        return None
    return isinstance(runtimes, dict) and any('nvidia' in str(k).lower() for k in runtimes)


def _get(port, path, timeout=0.8):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # loopback only: never through a proxy
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', headers={'Accept': 'application/json'})
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read(READ_LIMIT).decode('utf-8', 'replace'))


def services():
    """[{kind, port, models}] for each usual model service that answers on this computer's loopback address in its own shape."""
    out = []
    for kind, port, path in SERVICES:
        try:
            data = _get(port, path)
        except Exception:
            continue
        if kind == 'ollama':
            rows = data.get('models') if isinstance(data, dict) else None
            names = [m.get('name') or m.get('model') for m in rows if isinstance(m, dict)] if isinstance(rows, list) else None
        else:
            rows = data.get('data') if isinstance(data, dict) else None
            names = [m.get('id') for m in rows if isinstance(m, dict)] if isinstance(rows, list) else None
        if names is None:
            continue   # something else answers on that port: not a model service
        kept = [_clean(n, 120) for n in names if isinstance(n, str) and n.strip()][:MAX_MODELS]
        out.append(dict(kind=kind, port=port, models=list(dict.fromkeys(kept))))
    return out


def _memory_mb():
    try:
        from . import development   # the same reading Docker work reports (Linux, Windows, macOS)
        return int(development._memory_mb() or 0) or None
    except Exception:
        pass
    try:
        with open('/proc/meminfo', encoding='ascii') as handle:
            for line in handle:
                if line.startswith('MemTotal:'):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    text = _run(['sysctl', '-n', 'hw.memsize'])
    try:
        return int(text.strip()) // 1048576 if text else None
    except ValueError:
        return None


def hardware():
    """{cpus, memory_mb, disk_free_gb}: this computer's size, for the hub's model-size advice. Free disk is the home folder's drive."""
    try:
        free = shutil.disk_usage(os.path.expanduser('~')).free // (1024 ** 3)
    except OSError:
        free = None
    mem = _memory_mb()
    return dict(cpus=min(os.cpu_count() or 0, 4096) or None, memory_mb=min(mem, 67108864) if mem else None, disk_free_gb=free)


def look():
    return dict(gpus=gpus(), gpu_containers=gpu_containers(), services=services(), os=sys.platform[:20], arch=platform.machine()[:20],
                **hardware())


TEST_PROMPT = 'Reply with the single word: ready'


def _post(port, path, body, timeout):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # loopback only: never through a proxy
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=json.dumps(body).encode('utf-8'),
                                 headers={'Content-Type': 'application/json', 'Accept': 'application/json'}, method='POST')
    with opener.open(req, timeout=timeout) as r:
        return json.loads(r.read(READ_LIMIT).decode('utf-8', 'replace'))


def run_test(kind, port, model, timeout=90, keep_alive_minutes=0):
    """One tiny generation on this computer's own service: {ok, seconds, tokens, error}. The answer is read only to see that one came."""
    port_of = {k: p for k, p, _ in SERVICES}
    if kind not in port_of or port != port_of[kind]:
        return dict(ok=False, seconds=None, tokens=None, error='not a service this client tests')
    listed = next((s['models'] for s in services() if s['kind'] == kind), None)
    if listed is None:
        return dict(ok=False, seconds=None, tokens=None, error=f'{kind} does not answer on this computer now')
    if model not in listed:
        return dict(ok=False, seconds=None, tokens=None, error=f'{kind} does not list that model here, so it was not tested (nothing is downloaded)')
    started = time.monotonic()
    try:
        if kind == 'ollama':
            body = dict(model=model, prompt=TEST_PROMPT, stream=False, options=dict(num_predict=8))
            if type(keep_alive_minutes) is int and 0 < keep_alive_minutes <= 1440:
                body['keep_alive'] = f'{keep_alive_minutes}m'   # 1.75.0: the owner's idle unload
            data = _post(port, '/api/generate', body, timeout)
            answered = bool(str(data.get('response') or '').strip()) if isinstance(data, dict) else False
            tokens = data.get('eval_count') if isinstance(data, dict) else None
        else:
            data = _post(port, '/v1/chat/completions', dict(model=model, messages=[dict(role='user', content=TEST_PROMPT)], max_tokens=8,
                                                            stream=False), timeout)
            choice = (data.get('choices') or [{}])[0] if isinstance(data, dict) else {}
            answered = bool(str(((choice or {}).get('message') or {}).get('content') or '').strip())
            tokens = ((data.get('usage') or {}).get('completion_tokens')) if isinstance(data, dict) else None
    except Exception as e:
        return dict(ok=False, seconds=round(time.monotonic() - started, 2), tokens=None, error=_clean(type(e).__name__ + ': ' + str(e), 160))
    secs = round(time.monotonic() - started, 2)
    return dict(ok=answered, seconds=secs, tokens=tokens if type(tokens) is int else None, error='' if answered else 'the service gave no answer')


def report(hub, force=False):
    """Receiver, at check-in: ask the hub whether to look, and look and send only when it says so. Returns what was sent, or None."""
    conf = hub.agent_config() or {}
    if conf.get('look_for_ai') is False:
        return None
    now = time.monotonic()
    if not force and _ASKED[0] and now - _ASKED[0] < ASK_EVERY:
        return None
    _ASKED[0] = now
    try:
        answer = hub.api('setup_found_report', _retries=False, _timeout=30)
    except RuntimeError as e:
        if 'Unknown operation' not in str(e):
            hub.log('Looking for AI here: ' + str(e)[:200])
        return None
    if not isinstance(answer, dict):
        return None
    limits = answer.get('limits') if isinstance(answer.get('limits'), dict) else {}
    hold = bool(limits.get('paused')) or quiet_now(limits)   # 1.75.0: nothing starts while paused or in quiet hours; it waits
    tests = [] if hold else (answer.get('tests') or [])
    if tests and isinstance(tests, list):
        if conf.get('test_local_ai') is False:
            results = [dict(id=t.get('id'), ok=False, error='this computer refuses tests (agent.json test_local_ai false)') for t in tests[:3]
                       if isinstance(t, dict)]
        else:
            results = [dict(run_test(t.get('kind'), t.get('port'), t.get('model'), keep_alive_minutes=limits.get('keep_alive_minutes') or 0),
                            id=t.get('id')) for t in tests[:3] if isinstance(t, dict)]
        try:
            hub.api('setup_found_report', _retries=False, _timeout=30, tested=results)
        except RuntimeError as e:
            hub.log('Testing a model here: could not tell the hub: ' + str(e)[:200])
    done = do_jobs([] if hold else answer.get('jobs') or [], conf)
    if done:
        try:
            hub.api('setup_found_report', _retries=False, _timeout=30, jobs_done=done)
            for d in done:
                if d['state'] != 'running':
                    _PULLS.pop(d['id'], None)   # told: forget a finished download
        except RuntimeError as e:
            hub.log('Model jobs here: could not tell the hub: ' + str(e)[:200])
    if not answer.get('look_now'):
        return None
    found = look()
    try:
        hub.api('setup_found_report', _retries=False, _timeout=30, found=found)
    except RuntimeError as e:
        hub.log('Looking for AI here: could not tell the hub: ' + str(e)[:200])
        return None
    return found


# ---- 1.75.0: model jobs in this computer's own Ollama, and the owner's limits ----
REGISTRY = 'https://registry.ollama.ai'
MODEL_RE = re.compile(r'^[a-z0-9][a-z0-9._-]{0,63}(/[a-z0-9][a-z0-9._-]{0,63})?(:[A-Za-z0-9][A-Za-z0-9._-]{0,63})?$')
OLLAMA_PORT = 11434
LICENSE_LIMIT = 4000
_PULLS = {}          # job id: {model, state, completed, total, error}
_PULLS_LOCK = threading.Lock()


def quiet_now(limits, now=None):
    """Whether this computer's own clock is inside the owner's quiet hours (minutes after midnight; start after end wraps past midnight)."""
    a, b = (limits or {}).get('quiet_start'), (limits or {}).get('quiet_end')
    if type(a) is not int or type(b) is not int or a == b:
        return False
    t = time.localtime(now)
    m = t.tm_hour * 60 + t.tm_min
    return a <= m < b if a < b else (m >= a or m < b)


def _split(model):
    name, _, tag = model.partition(':')
    return (name if '/' in name else 'library/' + name), tag or 'latest'


def _registry(path, accept, limit):
    req = urllib.request.Request(REGISTRY + path, headers={'Accept': accept, 'User-Agent': 'aihub-client'})
    with urllib.request.urlopen(req, timeout=20) as r:   # the usual proxy settings apply: this is the Ollama library, not this computer
        if not r.geturl().startswith('https://'):
            raise ValueError('the library answered over plain http')
        return r.read(limit)


def model_details(model):
    """{ok, size_bytes, parameters, quantization, family, license_name, license, error}: what the Ollama library says about a model.
    Reads its manifest, its small config and the first part of its license; downloads none of the model."""
    if not isinstance(model, str) or not MODEL_RE.match(model):
        return dict(ok=False, error='not an Ollama library model name')
    name, tag = _split(model)
    try:
        man = json.loads(_registry(f'/v2/{name}/manifests/{tag}', 'application/vnd.docker.distribution.manifest.v2+json', READ_LIMIT))
        layers = man.get('layers') or []
        size = sum(int(l.get('size') or 0) for l in layers if isinstance(l, dict))
        conf = {}
        digest = (man.get('config') or {}).get('digest')
        if isinstance(digest, str) and re.fullmatch(r'sha256:[0-9a-f]{64}', digest):
            conf = json.loads(_registry(f'/v2/{name}/blobs/{digest}', 'application/octet-stream', 65536))
        text = ''
        lic = next((l for l in layers if isinstance(l, dict) and l.get('mediaType') == 'application/vnd.ollama.image.license'), None)
        if lic and isinstance(lic.get('digest'), str) and re.fullmatch(r'sha256:[0-9a-f]{64}', lic['digest']):
            text = _registry(f'/v2/{name}/blobs/{lic["digest"]}', 'text/plain', LICENSE_LIMIT).decode('utf-8', 'replace')
    except Exception as e:
        return dict(ok=False, error=_clean(type(e).__name__ + ': ' + str(e), 160))
    first = next((ln.strip() for ln in text.splitlines() if ln.strip()), '')
    return dict(ok=size > 0, size_bytes=size or None, parameters=_clean(conf.get('model_type') or '', 20),
                quantization=_clean(conf.get('file_type') or '', 20), family=_clean(conf.get('model_family') or '', 40),
                license_name=_clean(first, 60), license=_clean(text, 600), error='' if size else 'the library listed no model files')


def _pull(jid, model):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # this computer's own Ollama, never through a proxy
    req = urllib.request.Request(f'http://127.0.0.1:{OLLAMA_PORT}/api/pull', method='POST',
                                 data=json.dumps(dict(model=model, name=model, stream=True)).encode('utf-8'),
                                 headers={'Content-Type': 'application/json'})
    state, error = 'failed', 'the download ended without a word from Ollama'
    try:
        with opener.open(req, timeout=600) as r:
            for line in r:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get('error'):
                    error = _clean(str(d['error']), 160)
                    break
                with _PULLS_LOCK:
                    p = _PULLS[jid]
                    if isinstance(d.get('total'), int):
                        p['total'], p['completed'] = d['total'], d.get('completed') if isinstance(d.get('completed'), int) else 0
                if d.get('status') == 'success':
                    state, error = 'done', ''
                    break
    except Exception as e:
        error = _clean(type(e).__name__ + ': ' + str(e), 160)
    with _PULLS_LOCK:
        _PULLS[jid].update(state=state, error=error)


def start_pull(jid, model):
    """Ask this computer's own Ollama to pull a model in the background; the next check-ins report how far it got."""
    with _PULLS_LOCK:
        if jid in _PULLS:
            return
        _PULLS[jid] = dict(model=model, state='running', completed=None, total=None, error='')
    threading.Thread(target=_pull, args=(jid, model), name='aihub-ollama-pull', daemon=True).start()


def remove_model(model):
    listed = next((s['models'] for s in services() if s['kind'] == 'ollama'), None)
    if listed is None:
        return dict(ok=False, error='Ollama does not answer on this computer now')
    if model not in listed:
        return dict(ok=True, error='')   # already gone
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(f'http://127.0.0.1:{OLLAMA_PORT}/api/delete', method='DELETE',
                                 data=json.dumps(dict(model=model, name=model)).encode('utf-8'), headers={'Content-Type': 'application/json'})
    try:
        with opener.open(req, timeout=60) as r:
            r.read(READ_LIMIT)
    except Exception as e:
        return dict(ok=False, error=_clean(type(e).__name__ + ': ' + str(e), 160))
    return dict(ok=True, error='')


def do_jobs(jobs, conf):
    """Run the model jobs the hub handed out and report every download still under way or just finished: [{id, state, ...}]."""
    out = []
    for j in jobs[:3] if isinstance(jobs, list) else []:
        if not isinstance(j, dict) or not isinstance(j.get('id'), str):
            continue
        jid, action, model = j['id'], j.get('action'), j.get('model')
        if conf.get('manage_local_models') is False:
            out.append(dict(id=jid, state='failed', error='this computer refuses model jobs (agent.json manage_local_models false)'))
        elif not isinstance(model, str) or not MODEL_RE.match(model):
            out.append(dict(id=jid, state='failed', error='not an Ollama library model name'))
        elif action == 'details':
            d = model_details(model)
            out.append(dict(id=jid, state='done' if d.get('ok') else 'failed', error=d.get('error', ''),
                            details={k: d.get(k) for k in ('size_bytes', 'parameters', 'quantization', 'family', 'license_name', 'license')}))
        elif action == 'pull':
            if not any(s['kind'] == 'ollama' for s in services()):
                out.append(dict(id=jid, state='failed', error='Ollama does not answer on this computer now'))
            else:
                start_pull(jid, model)
        elif action == 'remove':
            r = remove_model(model)
            out.append(dict(id=jid, state='done' if r['ok'] else 'failed', error=r['error']))
        else:
            out.append(dict(id=jid, state='failed', error='not a job this client knows'))
    with _PULLS_LOCK:
        for jid, p in _PULLS.items():
            out.append(dict(id=jid, state=p['state'], error=p['error'], completed=p['completed'], total=p['total']))
    return out[:6]
